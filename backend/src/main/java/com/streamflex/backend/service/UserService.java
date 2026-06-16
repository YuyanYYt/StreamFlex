package com.streamflex.backend.service;

import com.streamflex.backend.dto.RegisterRequest;
import com.streamflex.backend.dto.UpdateProfileRequest;
import com.streamflex.backend.model.SeedUserAccount;
import com.streamflex.backend.model.UserAccount;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

@Service
public class UserService {

    private final Map<String, UserAccount> usersById = new ConcurrentHashMap<>();
    private final Map<String, String> userIdsByEmail = new ConcurrentHashMap<>();

    public UserService(SeedDataService seedDataService) {
        seedDataService.userItems().forEach(this::registerSeedUser);
        registerDefaultAdmin();
    }

    public Optional<UserAccount> findById(String userId) {
        return Optional.ofNullable(usersById.get(userId));
    }

    public Optional<UserAccount> findActiveById(String userId) {
        return findById(userId).filter(user -> !user.isDisabled());
    }

    public UserAccount requireUser(String userId) {
        return findById(userId)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "用户不存在"));
    }

    public UserAccount requireAdmin(String userId) {
        UserAccount user = requireUser(userId);
        if (!user.isAdmin()) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "需要管理员权限");
        }
        return user;
    }

    public UserAccount register(RegisterRequest request) {
        String email = normalizeEmail(request.email());
        if (userIdsByEmail.containsKey(email)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该邮箱已注册");
        }

        UserAccount user = new UserAccount(
            "u-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12),
            request.nickname().trim(),
            email,
            hashPassword(request.password()),
            null,
            request.phone(),
            false,
            null,
            false,
            false
        );

        usersById.put(user.getId(), user);
        userIdsByEmail.put(email, user.getId());
        return user;
    }

    public UserAccount authenticate(String email, String rawPassword) {
        String userId = userIdsByEmail.get(normalizeEmail(email));
        if (userId == null) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "邮箱或密码错误");
        }

        UserAccount user = usersById.get(userId);
        if (
            user == null ||
            !MessageDigest.isEqual(
                user.getPasswordHash().getBytes(StandardCharsets.UTF_8),
                hashPassword(rawPassword).getBytes(StandardCharsets.UTF_8)
            )
        ) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "邮箱或密码错误");
        }
        if (user.isDisabled()) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "账号已被停用");
        }
        return user;
    }

    public UserAccount activateVip(String userId) {
        UserAccount user = requireUser(userId);
        user.activateVip();
        return user;
    }

    public UserAccount updateVipStatus(String userId, boolean active) {
        UserAccount user = requireUser(userId);
        user.updateVipStatus(active);
        return user;
    }

    public UserAccount updateDisabledStatus(String userId, boolean disabled) {
        UserAccount user = requireUser(userId);
        if ("u-admin".equals(user.getId()) && disabled) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "默认管理员不能被停用");
        }
        user.updateDisabledStatus(disabled);
        return user;
    }

    public UserAccount updateProfile(String userId, UpdateProfileRequest request) {
        UserAccount user = requireUser(userId);
        String phone = request.phone() == null || request.phone().isBlank() ? null : request.phone().trim();
        String avatarUrl = request.avatarUrl() == null || request.avatarUrl().isBlank() ? null : request.avatarUrl().trim();
        user.updateProfile(request.nickname().trim(), phone, avatarUrl);
        return user;
    }

    public List<UserAccount> listUsers() {
        return usersById.values().stream()
            .sorted(Comparator.comparing(UserAccount::getEmail))
            .toList();
    }

    public long countUsers() {
        return usersById.size();
    }

    public long countVipUsers() {
        return usersById.values().stream().filter(UserAccount::isVipActive).count();
    }

    public long countDisabledUsers() {
        return usersById.values().stream().filter(UserAccount::isDisabled).count();
    }

    public long countTotalFavorites() {
        return usersById.values().stream().mapToLong(user -> user.getFavoritesSnapshot().size()).sum();
    }

    public long countFavoritesForMedia(String mediaId) {
        return usersById.values().stream().filter(user -> user.hasFavorite(mediaId)).count();
    }

    public long countTotalHistoryEntries() {
        return usersById.values().stream().mapToLong(UserAccount::getHistoryCount).sum();
    }

    public void purgeMediaReferences(String mediaId) {
        usersById.values().forEach(user -> user.purgeMediaReferences(mediaId));
    }

    private void registerSeedUser(SeedUserAccount seedUserAccount) {
        UserAccount user = new UserAccount(
            seedUserAccount.id(),
            seedUserAccount.nickname(),
            normalizeEmail(seedUserAccount.email()),
            hashPassword(seedUserAccount.password()),
            seedUserAccount.avatarUrl(),
            seedUserAccount.phone(),
            seedUserAccount.vipActive(),
            seedUserAccount.vipExpireAt(),
            false,
            seedUserAccount.disabled()
        );
        user.addFavorites(seedUserAccount.favorites());
        user.addHistory(seedUserAccount.watchHistory());
        usersById.put(user.getId(), user);
        userIdsByEmail.put(user.getEmail(), user.getId());
    }

    private void registerDefaultAdmin() {
        UserAccount admin = new UserAccount(
            "u-admin",
            "StreamFlex 管理员",
            normalizeEmail("admin@streamflex.dev"),
            hashPassword("StreamFlexAdmin123!"),
            null,
            null,
            true,
            null,
            true,
            false
        );
        usersById.put(admin.getId(), admin);
        userIdsByEmail.put(admin.getEmail(), admin.getId());
    }

    private String normalizeEmail(String email) {
        return email.trim().toLowerCase();
    }

    private String hashPassword(String value) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            return Base64.getEncoder().encodeToString(digest.digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception exception) {
            throw new IllegalStateException("Unable to hash password", exception);
        }
    }
}
