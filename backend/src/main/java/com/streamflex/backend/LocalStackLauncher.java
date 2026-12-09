package com.streamflex.backend;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;
import org.springframework.boot.SpringApplication;
import org.springframework.context.ConfigurableApplicationContext;

/**
 * IntelliJ IDEA entry point for the complete local development stack.
 *
 * <p>This deliberately uses {@link ProcessBuilder} instead of shell scripts so
 * executable paths containing spaces or Chinese characters remain intact.</p>
 */
public final class LocalStackLauncher {

    private static final String HOST = "127.0.0.1";
    private static final Duration STARTUP_TIMEOUT = Duration.ofSeconds(45);
    private static final int DEFAULT_FRONTEND_PORT = 5173;
    private static final int DEFAULT_BACKEND_PORT = 8080;
    private static final int DEFAULT_AGENT_PORT = 8090;
    private static final String DEFAULT_CORS_ORIGINS =
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173";
    private static final List<ManagedProcess> CHILDREN = new CopyOnWriteArrayList<>();
    private static volatile ConfigurableApplicationContext BACKEND_CONTEXT;

    private LocalStackLauncher() {
    }

    public static void main(String[] args) throws Exception {
        Path workspace = locateWorkspaceRoot(Path.of(System.getProperty("user.dir")));
        int frontendPort = selectPort("STREAMFLEX_FRONTEND_PORT", DEFAULT_FRONTEND_PORT, 5199, Set.of());
        int backendPort = selectPort("STREAMFLEX_BACKEND_PORT", DEFAULT_BACKEND_PORT, 8099, Set.of(frontendPort));
        int agentPort = selectPort("STREAMFLEX_AGENT_PORT", DEFAULT_AGENT_PORT, 8199, Set.of(frontendPort, backendPort));
        configureRuntimePorts(frontendPort, backendPort, agentPort);
        configureRedisNamespace(workspace);
        System.setProperty("server.address", HOST);
        System.setProperty("server.port", Integer.toString(backendPort));

        Runtime.getRuntime().addShutdownHook(
            new Thread(LocalStackLauncher::shutdown, "streamflex-local-stack-shutdown")
        );

        try {
            ManagedProcess redis = prepareRedis(workspace);
            ManagedProcess agent = startAgent(workspace, agentPort);

            if (redis != null) {
                awaitPort(redis, 6379);
            }
            awaitPort(agent, agentPort);

            System.out.println("[StreamFlex] AI Agent 已就绪，正在启动 Spring Boot 后端。");
            BACKEND_CONTEXT = SpringApplication.run(StreamFlexBackendApplication.class, args);

            ManagedProcess frontend = startFrontend(workspace, frontendPort, backendPort);
            awaitPort(frontend, frontendPort);

            System.out.printf(
                "[StreamFlex] 前端已就绪：http://%s:%d/；API：%s:%d；AI Agent：%s:%d。%n",
                HOST, frontendPort, HOST, backendPort, HOST, agentPort
            );
        } catch (Exception exception) {
            shutdown();
            throw exception;
        }
    }

    private static void shutdown() {
        ConfigurableApplicationContext backend = BACKEND_CONTEXT;
        BACKEND_CONTEXT = null;
        if (backend != null) {
            backend.close();
        }
        stopChildren();
    }

    // Separate worktrees use separate databases, so their Redis caches must also be isolated.
    static void configureRedisNamespace(Path workspace) throws IOException {
        String explicitPrefix = System.getenv("REDIS_KEY_PREFIX");
        if ((explicitPrefix == null || explicitPrefix.isBlank())
            && System.getProperty("streamflex.redis.key-prefix") == null) {
            String workspaceId = UUID.nameUUIDFromBytes(
                workspace.toRealPath().toString().getBytes(StandardCharsets.UTF_8)
            ).toString();
            System.setProperty("streamflex.redis.key-prefix", "streamflex:local:" + workspaceId + ":");
        }
    }

    private static ManagedProcess prepareRedis(Path workspace) throws IOException {
        if (isPortOpen(6379)) {
            System.out.println("[StreamFlex] 检测到 6379 端口已有 Redis，直接复用现有服务。");
            return null;
        }

        Optional<Path> executable = findRedisExecutable(workspace);
        if (executable.isEmpty()) {
            System.setProperty("streamflex.redis.enabled", "false");
            System.out.println(
                "[StreamFlex] 未找到 redis-server，已关闭 Redis 缓存并使用数据库回退；其余服务继续启动。"
            );
            return null;
        }

        Path redisExecutable = executable.get();
        return start(
            "Redis",
            redisExecutable.getParent(),
            List.of(
                redisExecutable.toString(),
                "--port", "6379",
                "--bind", HOST,
                "--protected-mode", "yes",
                "--save", "",
                "--appendonly", "no"
            )
        );
    }

    private static Optional<Path> findRedisExecutable(Path workspace) throws IOException {
        Path redisRoot = workspace.resolve(".runtime").resolve("redis");
        String executableName = isWindows() ? "redis-server.exe" : "redis-server";
        if (Files.isDirectory(redisRoot)) {
            try (Stream<Path> paths = Files.walk(redisRoot, 3)) {
                Optional<Path> bundled = paths
                    .filter(LocalStackLauncher::isUsableExecutable)
                    .filter(path -> path.getFileName().toString().equalsIgnoreCase(executableName))
                    .findFirst();
                if (bundled.isPresent()) {
                    return bundled;
                }
            }
        }
        return findExecutableOnPath(executableName);
    }

    private static ManagedProcess startAgent(Path workspace, int port) throws Exception {
        Path agentRoot = workspace.resolve("ai-agent");
        Path python = findVirtualEnvironmentPython(agentRoot);
        requireExecutable(python, "Python 虚拟环境");
        String storyRoot = inspectAgentRuntime(python, agentRoot);
        System.setProperty("streamflex.story.data-dir", storyRoot);
        String token = System.getenv("AGENT_INTERNAL_TOKEN");
        if (token == null || token.isBlank()) token = UUID.randomUUID().toString();
        System.setProperty("streamflex.ai.agent-token", token);
        return start(
            "AI Agent",
            agentRoot,
            List.of(
                python.toString(),
                "-m", "uvicorn",
                "app.main:app",
                "--host", HOST,
                "--port", Integer.toString(port)
            ), Map.of("AGENT_INTERNAL_TOKEN", token, "STORY_DATA_DIR", storyRoot)
        );
    }

    private static Path findVirtualEnvironmentPython(Path agentRoot) {
        Path virtualEnvironment = agentRoot.resolve(".venv");
        List<Path> candidates = isWindows()
            ? List.of(
                virtualEnvironment.resolve("Scripts").resolve("python.exe"),
                virtualEnvironment.resolve("bin").resolve("python")
            )
            : List.of(
                virtualEnvironment.resolve("bin").resolve("python"),
                virtualEnvironment.resolve("bin").resolve("python3"),
                virtualEnvironment.resolve("Scripts").resolve("python.exe")
            );
        return candidates.stream()
            .filter(LocalStackLauncher::isUsableExecutable)
            .findFirst()
            .orElse(candidates.get(0));
    }

    private static ManagedProcess startFrontend(Path workspace, int frontendPort, int backendPort) throws IOException {
        Path frontendRoot = workspace.resolve("frontend");
        Path vite = frontendRoot.resolve("node_modules").resolve("vite").resolve("bin").resolve("vite.js");
        requireExecutable(vite, "Vite");
        String node = findNodeExecutable();
        return start(
            "Frontend",
            frontendRoot,
            List.of(node, vite.toString(), "--host", HOST, "--port", Integer.toString(frontendPort), "--strictPort"),
            Map.of("VITE_BACKEND_URL", "http://" + HOST + ":" + backendPort)
        );
    }

    private static ManagedProcess start(
        String name,
        Path workingDirectory,
        List<String> command
    ) throws IOException {
        return start(name, workingDirectory, command, Map.of());
    }

    private static ManagedProcess start(
        String name,
        Path workingDirectory,
        List<String> command,
        Map<String, String> extraEnvironment
    ) throws IOException {
        ProcessBuilder builder = new ProcessBuilder(command);
        builder.directory(workingDirectory.toFile());
        builder.environment().put("PYTHONUNBUFFERED", "1");
        builder.environment().putAll(extraEnvironment);
        builder.inheritIO();
        Process process = builder.start();
        ManagedProcess managed = new ManagedProcess(name, process);
        CHILDREN.add(managed);
        System.out.printf("[StreamFlex] 已启动 %s（PID %d）。%n", name, process.pid());
        return managed;
    }

    private static void awaitPort(ManagedProcess managed, int port) throws Exception {
        long deadline = System.nanoTime() + STARTUP_TIMEOUT.toNanos();
        while (System.nanoTime() < deadline) {
            if (!managed.process().isAlive()) {
                throw new IllegalStateException(
                    managed.name() + " 启动失败，退出码：" + managed.process().exitValue()
                );
            }
            if (isPortOpen(port)) {
                return;
            }
            Thread.sleep(150);
        }
        throw new IllegalStateException(
            managed.name() + " 未在 " + STARTUP_TIMEOUT.toSeconds() + " 秒内监听端口 " + port
        );
    }

    private static int selectPort(String environmentName, int firstPort, int lastPort, Set<Integer> reservedPorts) {
        String explicitValue = System.getenv(environmentName);
        if (explicitValue != null && !explicitValue.isBlank()) {
            int requestedPort;
            try {
                requestedPort = Integer.parseInt(explicitValue.trim());
            } catch (NumberFormatException exception) {
                throw new IllegalArgumentException(environmentName + " 必须是有效端口号：" + explicitValue, exception);
            }
            if (requestedPort < 1 || requestedPort > 65535) {
                throw new IllegalArgumentException(environmentName + " 超出有效端口范围：" + requestedPort);
            }
            if (reservedPorts.contains(requestedPort) || isPortOpen(requestedPort)) {
                throw new IllegalStateException(environmentName + " 指定的端口已被占用：" + requestedPort);
            }
            return requestedPort;
        }

        for (int port = firstPort; port <= lastPort; port++) {
            if (!reservedPorts.contains(port) && !isPortOpen(port)) {
                if (port != firstPort) {
                    System.out.printf("[StreamFlex] 默认端口 %d 已占用，改用 %d。%n", firstPort, port);
                }
                return port;
            }
        }
        throw new IllegalStateException(
            "端口范围 " + firstPort + "-" + lastPort + " 均不可用；可通过 " + environmentName + " 指定端口。"
        );
    }

    private static void configureRuntimePorts(int frontendPort, int backendPort, int agentPort) {
        System.setProperty("streamflex.ai.agent-url", "http://" + HOST + ":" + agentPort);

        String configuredOrigins = System.getenv("CORS_ORIGINS");
        if (configuredOrigins == null || configuredOrigins.isBlank()) {
            configuredOrigins = DEFAULT_CORS_ORIGINS;
        }
        LinkedHashSet<String> origins = new LinkedHashSet<>();
        for (String origin : configuredOrigins.split(",")) {
            if (!origin.isBlank()) {
                origins.add(origin.trim());
            }
        }
        origins.add("http://localhost:" + frontendPort);
        origins.add("http://127.0.0.1:" + frontendPort);
        System.setProperty("streamflex.security.cors-origins", String.join(",", origins));
    }

    private static String inspectAgentRuntime(Path python, Path workingDirectory) throws Exception {
        Process process = new ProcessBuilder(
            python.toString(), "-c", """
                import os, ssl
                from pathlib import Path
                from dotenv import load_dotenv
                load_dotenv(".env.local", override=False)
                print(ssl.OPENSSL_VERSION)
                print(Path(os.getenv("STORY_DATA_DIR") or "~/.local/share/streamflex/causal-story").expanduser().resolve())
                """
        )
            .directory(workingDirectory.toFile())
            .redirectErrorStream(true)
            .start();
        if (!process.waitFor(10, TimeUnit.SECONDS)) {
            process.destroyForcibly();
            throw new IllegalStateException("AI Agent Python 的 SSL 预检超时。");
        }
        String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8).trim();
        if (process.exitValue() != 0) {
            throw new IllegalStateException(
                "AI Agent Python 无法导入 ssl，无法启动安全的模型连接。输出：" + output
                    + "。请修复该 Python 对应的 OpenSSL 安装/链接后重试。"
            );
        }
        String[] lines = output.split("\\R");
        if (lines.length < 2) throw new IllegalStateException("无法解析剧情数据目录");
        System.out.println("[StreamFlex] Python SSL 可用：" + lines[lines.length - 2]);
        return lines[lines.length - 1];
    }

    private static boolean isPortOpen(int port) {
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress(HOST, port), 250);
            return true;
        } catch (IOException ignored) {
            return false;
        }
    }

    private static Path locateWorkspaceRoot(Path startingDirectory) {
        Path current = startingDirectory.toAbsolutePath().normalize();
        while (current != null) {
            if (Files.isRegularFile(current.resolve("frontend").resolve("package.json"))
                && Files.isRegularFile(current.resolve("backend").resolve("pom.xml"))
                && Files.isDirectory(current.resolve("ai-agent"))) {
                return current;
            }
            current = current.getParent();
        }
        throw new IllegalStateException(
            "无法从当前工作目录定位 StreamFlex 根目录：" + startingDirectory
        );
    }

    private static String findNodeExecutable() {
        String executable = isWindows() ? "node.exe" : "node";
        return findExecutableOnPath(executable)
            .map(Path::toString)
            .orElse(executable);
    }

    private static Optional<Path> findExecutableOnPath(String executable) {
        String pathValue = System.getenv("PATH");
        if (pathValue != null) {
            for (String item : pathValue.split(java.io.File.pathSeparator)) {
                Path candidate = Path.of(item).resolve(executable);
                if (isUsableExecutable(candidate)) {
                    return Optional.of(candidate.toAbsolutePath().normalize());
                }
            }
        }
        return Optional.empty();
    }

    private static boolean isWindows() {
        return System.getProperty("os.name", "")
            .toLowerCase(Locale.ROOT)
            .contains("win");
    }

    private static void requireExecutable(Path path, String label) {
        if (!isUsableExecutable(path)) {
            throw new IllegalStateException(label + " 不存在或不可执行：" + path);
        }
    }

    private static boolean isUsableExecutable(Path path) {
        return Files.isRegularFile(path) && (isWindows() || Files.isExecutable(path));
    }

    private static void stopChildren() {
        List<ManagedProcess> processes = new ArrayList<>(CHILDREN);
        Collections.reverse(processes);
        for (ManagedProcess managed : processes) {
            stopProcessTree(managed.process());
        }
        CHILDREN.clear();
    }

    private static void stopProcessTree(Process process) {
        List<ProcessHandle> descendants = new ArrayList<>(process.descendants().toList());
        Collections.reverse(descendants);
        descendants.forEach(ProcessHandle::destroy);
        process.destroy();
        try {
            if (!process.waitFor(2, java.util.concurrent.TimeUnit.SECONDS)) {
                descendants.stream()
                    .filter(ProcessHandle::isAlive)
                    .forEach(ProcessHandle::destroyForcibly);
                process.destroyForcibly();
            }
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            process.destroyForcibly();
        }
    }

    private record ManagedProcess(String name, Process process) {
    }
}
