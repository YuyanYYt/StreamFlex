package com.streamflex.backend.service;

import com.streamflex.backend.dto.RegisterRequest;
import com.streamflex.backend.dto.UpdateProfileRequest;
import com.streamflex.backend.config.BootstrapProperties;
import com.streamflex.backend.model.SeedUserAccount;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.model.WatchHistoryItem;
import com.streamflex.backend.repository.UserRepository;
import com.streamflex.backend.repository.WatchHistoryRepository;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.Comparator;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

@Service
public class UserService {

    private final UserRepository userRepository;
    private final WatchHistoryRepository watchHistoryRepository;
    private final PasswordEncoder passwordEncoder;
    private final BootstrapProperties bootstrapProperties;
    private final FileStorageService fileStorageService;

    public UserService(
        UserRepository userRepository,
        WatchHistoryRepository watchHistoryRepository,
        PasswordEncoder passwordEncoder,
        SeedDataService seedDataService,
        BootstrapProperties bootstrapProperties,
        FileStorageService fileStorageService
    ) {
        this.userRepository = userRepository;
        this.watchHistoryRepository = watchHistoryRepository;
        this.passwordEncoder = passwordEncoder;
        this.bootstrapProperties = bootstrapProperties;
        this.fileStorageService = fileStorageService;
        initializeSeedUsers(seedDataService);
    }

    @Transactional(readOnly = true)
    public Optional<UserAccount> findById(String userId) {
        return userRepository.findById(userId);
    }

    @Transactional(readOnly = true)
    public Optional<UserAccount> findActiveById(String userId) {
        return findById(userId).filter(user -> !user.isDisabled());
    }

    public Optional<UserRepository.AuthIdentity> findAuthIdentity(String userId) {
        return userRepository.findAuthIdentity(userId);
    }

    @Transactional(readOnly = true)
    public UserAccount requireUser(String userId) {
        return findById(userId)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "用户不存在"));
    }

    @Transactional(readOnly = true)
    public UserAccount requireAdmin(String userId) {
        UserAccount user = requireUser(userId);
        if (!user.isAdmin()) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "需要管理员权限");
        }
        return user;
    }

    @Transactional
    public UserAccount register(RegisterRequest request) {
        validatePasswordBytes(request.password());
        String email = normalizeEmail(request.email());
        if (userRepository.existsByEmailIgnoreCase(email)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该邮箱已注册");
        }

        UserAccount user = new UserAccount(
            "u-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12),
            request.nickname().trim(),
            email,
            passwordEncoder.encode(request.password()),
            null,
            normalizeNullable(request.phone()),
            false,
            null,
            false,
            false
        );

        try {
            return userRepository.saveAndFlush(user);
        } catch (DataIntegrityViolationException exception) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该邮箱已注册");
        }
    }

    @Transactional(readOnly = true)
    public UserAccount authenticate(String email, String rawPassword) {
        validatePasswordBytes(rawPassword);
        UserAccount user = userRepository.findByEmailIgnoreCase(normalizeEmail(email))
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.UNAUTHORIZED, "邮箱或密码错误"));
        if (!passwordEncoder.matches(rawPassword, user.getPasswordHash())) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "邮箱或密码错误");
        }
        if (user.isDisabled()) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "账号已被停用");
        }
        return user;
    }

    @Transactional
    public UserAccount activateVip(String userId) {
        return activateVip(userId, 365);
    }

    @Transactional
    public UserAccount activateVip(String userId, int durationDays) {
        UserAccount user = requireUser(userId);
        user.activateVip(durationDays);
        return userRepository.save(user);
    }

    @Transactional
    public UserAccount updateVipStatus(String userId, boolean active) {
        UserAccount user = requireUser(userId);
        user.updateVipStatus(active);
        return userRepository.save(user);
    }

    @Transactional
    public UserAccount updateDisabledStatus(String userId, boolean disabled) {
        UserAccount user = requireUser(userId);
        if ("u-admin".equals(user.getId()) && disabled) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "默认管理员不能被停用");
        }
        user.updateDisabledStatus(disabled);
        return userRepository.save(user);
    }

    @Transactional
    public UserAccount updateProfile(String userId, UpdateProfileRequest request) {
        UserAccount user = requireUser(userId);
        user.updateProfile(
            request.nickname().trim(),
            normalizeNullable(request.phone()),
            fileStorageService.resolveProfileAvatar(normalizeNullable(request.avatarUrl()), user.getAvatarUrl())
        );
        return userRepository.save(user);
    }

    @Transactional
    public UserAccount addFavorite(String userId, String mediaId) {
        UserAccount user = requireUser(userId);
        user.addFavorite(mediaId);
        return userRepository.save(user);
    }

    @Transactional
    public UserAccount removeFavorite(String userId, String mediaId) {
        UserAccount user = requireUser(userId);
        user.removeFavorite(mediaId);
        return userRepository.save(user);
    }

    @Transactional
    public void updateHistory(String userId, String mediaId, double progressSeconds, double durationSeconds) {
        requireExistingUser(userId);
        if (!Double.isFinite(progressSeconds) || !Double.isFinite(durationSeconds)
            || progressSeconds < 0 || durationSeconds < 0) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "播放进度与时长必须为有限的非负数");
        }
        double normalizedDuration = durationSeconds > 0 ? durationSeconds : progressSeconds;
        double percent = normalizedDuration > 0
            ? Math.min(100.0, Math.max(0.0, progressSeconds / normalizedDuration * 100.0))
            : 0.0;
        watchHistoryRepository.upsert(userId,
            new WatchHistoryItem(mediaId, progressSeconds, normalizedDuration, percent, Instant.now()));
    }

    @Transactional
    public void removeHistory(String userId, String mediaId) {
        requireExistingUser(userId);
        watchHistoryRepository.delete(userId, mediaId);
    }

    @Transactional
    public void clearHistory(String userId) {
        requireExistingUser(userId);
        watchHistoryRepository.deleteForUser(userId);
    }

    @Transactional(readOnly = true)
    public List<UserAccount> listUsers() {
        return userRepository.findAll().stream()
            .sorted(Comparator.comparing(UserAccount::getEmail))
            .toList();
    }

    @Transactional(readOnly = true)
    public long countUsers() {
        return userRepository.count();
    }

    @Transactional(readOnly = true)
    public long countVipUsers() {
        return userRepository.countActiveVipUsers(LocalDate.now(ZoneOffset.UTC));
    }

    @Transactional(readOnly = true)
    public long countDisabledUsers() {
        return userRepository.countByDisabledTrue();
    }

    @Transactional(readOnly = true)
    public long countTotalFavorites() {
        return userRepository.countAllFavorites();
    }

    @Transactional(readOnly = true)
    public long countFavoritesForMedia(String mediaId) {
        return userRepository.countFavoritesForMedia(mediaId);
    }

    @Transactional(readOnly = true)
    public long countTotalHistoryEntries() {
        return userRepository.countAllHistoryEntries();
    }

    @Transactional
    public void purgeMediaReferences(String mediaId) {
        userRepository.findAll().forEach(user -> user.removeFavoriteIfPresent(mediaId));
        watchHistoryRepository.deleteForMedia(mediaId);
    }

    private void requireExistingUser(String userId) {
        if (!userRepository.existsById(userId)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "用户不存在");
        }
    }

    private void initializeSeedUsers(SeedDataService seedDataService) {
        if (bootstrapProperties.isSeedDemoUsers()) {
            seedDataService.userItems().forEach(this::registerSeedUserIfMissing);
        }
        registerDefaultAdminIfMissing();
    }

    private void registerSeedUserIfMissing(SeedUserAccount seed) {
        if (userRepository.existsById(seed.id()) || userRepository.existsByEmailIgnoreCase(seed.email())) {
            return;
        }
        UserAccount user = new UserAccount(
            seed.id(),
            seed.nickname(),
            normalizeEmail(seed.email()),
            passwordEncoder.encode(seed.password()),
            seed.avatarUrl(),
            seed.phone(),
            seed.vipActive(),
            seed.vipExpireAt(),
            false,
            seed.disabled()
        );
        user.addFavorites(seed.favorites());
        user.addHistory(seed.watchHistory());
        userRepository.save(user);
    }

    private void registerDefaultAdminIfMissing() {
        String adminEmail = normalizeEmail(bootstrapProperties.getAdminEmail());
        if (userRepository.existsById("u-admin") || userRepository.existsByEmailIgnoreCase(adminEmail)) {
            return;
        }
        userRepository.save(new UserAccount(
            "u-admin",
            "StreamFlex 管理员",
            adminEmail,
            passwordEncoder.encode(bootstrapProperties.getAdminPassword()),
            null,
            null,
            true,
            LocalDate.now(ZoneOffset.UTC).plusYears(100),
            true,
            false
        ));
    }

    private void validatePasswordBytes(String password) {
        if (password != null && password.getBytes(StandardCharsets.UTF_8).length > 72) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "密码的 UTF-8 编码不能超过 72 字节，请缩短密码（中文通常每字占 3 字节）");
        }
    }

    private String normalizeEmail(String email) {
        return email.trim().toLowerCase();
    }

    private String normalizeNullable(String value) {
        return value == null || value.isBlank() ? null : value.trim();
    }
}
