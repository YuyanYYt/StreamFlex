package com.streamflex.backend;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.stream.Stream;

/**
 * IntelliJ IDEA entry point for the complete local development stack.
 *
 * <p>This deliberately uses {@link ProcessBuilder} instead of shell scripts so
 * executable paths containing spaces or Chinese characters remain intact.</p>
 */
public final class LocalStackLauncher {

    private static final String HOST = "127.0.0.1";
    private static final Duration STARTUP_TIMEOUT = Duration.ofSeconds(45);
    private static final List<ManagedProcess> CHILDREN = new CopyOnWriteArrayList<>();

    private LocalStackLauncher() {
    }

    public static void main(String[] args) throws Exception {
        Path workspace = locateWorkspaceRoot(Path.of(System.getProperty("user.dir")));
        ensurePortsAreFree(5173, 8080, 8090);
        System.setProperty("server.address", HOST);

        Runtime.getRuntime().addShutdownHook(
            new Thread(LocalStackLauncher::stopChildren, "streamflex-local-stack-shutdown")
        );

        try {
            ManagedProcess redis = prepareRedis(workspace);
            ManagedProcess agent = startAgent(workspace);
            ManagedProcess frontend = startFrontend(workspace);

            if (redis != null) {
                awaitPort(redis, 6379);
            }
            awaitPort(agent, 8090);
            awaitPort(frontend, 5173);

            System.out.println("[StreamFlex] 本地依赖与前端已就绪，正在启动 Spring Boot 后端。");
            StreamFlexBackendApplication.main(args);
        } catch (Exception exception) {
            stopChildren();
            throw exception;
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

    private static ManagedProcess startAgent(Path workspace) throws IOException {
        Path agentRoot = workspace.resolve("ai-agent");
        Path python = findVirtualEnvironmentPython(agentRoot);
        requireExecutable(python, "Python 虚拟环境");
        return start(
            "AI Agent",
            agentRoot,
            List.of(
                python.toString(),
                "-m", "uvicorn",
                "app.main:app",
                "--host", HOST,
                "--port", "8090"
            )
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

    private static ManagedProcess startFrontend(Path workspace) throws IOException {
        Path frontendRoot = workspace.resolve("frontend");
        Path vite = frontendRoot.resolve("node_modules").resolve("vite").resolve("bin").resolve("vite.js");
        requireExecutable(vite, "Vite");
        String node = findNodeExecutable();
        return start(
            "Frontend",
            frontendRoot,
            List.of(node, vite.toString(), "--host", HOST, "--port", "5173")
        );
    }

    private static ManagedProcess start(
        String name,
        Path workingDirectory,
        List<String> command
    ) throws IOException {
        ProcessBuilder builder = new ProcessBuilder(command);
        builder.directory(workingDirectory.toFile());
        builder.environment().put("PYTHONUNBUFFERED", "1");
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

    private static void ensurePortsAreFree(int... ports) {
        List<Integer> occupied = new ArrayList<>();
        for (int port : ports) {
            if (isPortOpen(port)) {
                occupied.add(port);
            }
        }
        if (!occupied.isEmpty()) {
            throw new IllegalStateException(
                "以下端口已被占用，请先停止旧的 StreamFlex 实例：" + occupied
            );
        }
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
