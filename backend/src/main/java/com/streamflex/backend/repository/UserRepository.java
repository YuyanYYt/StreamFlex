package com.streamflex.backend.repository;

import com.streamflex.backend.model.UserAccount;
import java.time.LocalDate;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface UserRepository extends JpaRepository<UserAccount, String> {

    interface AuthIdentity {
        String getId();
        String getEmail();
        String getNickname();
        boolean isAdmin();
    }

    @Query("select u.id as id, u.email as email, u.nickname as nickname, u.admin as admin from UserAccount u where u.id = :id and u.disabled = false")
    Optional<AuthIdentity> findAuthIdentity(@Param("id") String id);

    Optional<UserAccount> findByEmailIgnoreCase(String email);

    boolean existsByEmailIgnoreCase(String email);

    long countByDisabledTrue();

    @Query("""
        select count(u) from UserAccount u
        where u.admin = true or (u.vipActive = true and u.vipExpireAt >= :today)
        """)
    long countActiveVipUsers(@Param("today") LocalDate today);

    @Query("select count(f) from UserAccount u join u.favorites f")
    long countAllFavorites();

    @Query("select count(f) from UserAccount u join u.favorites f where f = :mediaId")
    long countFavoritesForMedia(@Param("mediaId") String mediaId);

    @Query("select count(h) from UserAccount u join u.watchHistory h")
    long countAllHistoryEntries();
}
