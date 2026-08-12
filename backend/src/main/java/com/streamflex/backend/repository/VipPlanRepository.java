package com.streamflex.backend.repository;

import com.streamflex.backend.model.VipPlanEntity;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface VipPlanRepository extends JpaRepository<VipPlanEntity, String> {

    List<VipPlanEntity> findByActiveTrueOrderByAmountCentsAsc();

    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
        update VipPlanEntity p
        set p.availableStock = p.availableStock - 1, p.version = p.version + 1
        where p.id = :planId and p.active = true and p.availableStock > 0
        """)
    int reserveOne(@Param("planId") String planId);

    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("""
        update VipPlanEntity p
        set p.availableStock = p.availableStock + 1, p.version = p.version + 1
        where p.id = :planId
        """)
    int releaseOne(@Param("planId") String planId);
}
