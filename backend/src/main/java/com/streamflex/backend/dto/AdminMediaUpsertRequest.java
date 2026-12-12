package com.streamflex.backend.dto;

import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Size;
import java.util.List;

public record AdminMediaUpsertRequest(
    @NotBlank(message = "内容类型不能为空")
    String type,
    @NotBlank(message = "标题不能为空")
    @Size(max = 80, message = "标题长度不能超过 80 个字符")
    String title,
    @Size(max = 100, message = "副标题长度不能超过 100 个字符")
    String subtitle,
    @NotEmpty(message = "至少填写一个分类")
    List<String> genres,
    @Min(value = 1900, message = "年份不能早于 1900")
    @Max(value = 2100, message = "年份不合法")
    int year,
    @NotBlank(message = "地区不能为空")
    @Size(max = 80, message = "地区不能超过 80 个字符")
    String region,
    @DecimalMin(value = "0.0", message = "评分不能低于 0")
    @DecimalMax(value = "10.0", message = "评分不能高于 10")
    double rating,
    @NotBlank(message = "时长不能为空")
    @Size(max = 32, message = "时长不能超过 32 个字符")
    String duration,
    @NotBlank(message = "清晰度不能为空")
    @Size(max = 40, message = "清晰度不能超过 40 个字符")
    String quality,
    boolean vipOnly,
    @Size(max = 1000, message = "封面地址不能超过 1000 个字符")
    String posterUrl,
    @NotBlank(message = "视频地址不能为空")
    @Size(max = 1000, message = "视频地址不能超过 1000 个字符")
    String videoUrl,
    @NotBlank(message = "简介不能为空")
    @Size(max = 800, message = "简介长度不能超过 800 个字符")
    String description,
    List<String> tags,
    @NotBlank(message = "状态不能为空")
    String status,
    @DecimalMin(value = "0.0", message = "热度权重不能低于 0")
    double rankScore,
    @NotBlank(message = "发布时间不能为空")
    @Size(max = 40, message = "发布时间不能超过 40 个字符")
    String publishedAt,
    @NotBlank(message = "上映日期不能为空")
    @Size(max = 20, message = "上映日期不能超过 20 个字符")
    String releaseDate,
    @Size(max = 80, message = "徽章不能超过 80 个字符")
    String badge,
    @Size(max = 120, message = "创作者名称不能超过 120 个字符")
    String creatorName,
    @Size(max = 80, message = "关注人数不能超过 80 个字符")
    String creatorFollowers
) {
    public AdminMediaUpsertRequest withPoster(String url) {
        return new AdminMediaUpsertRequest(type, title, subtitle, genres, year, region, rating, duration,
            quality, vipOnly, url, videoUrl, description, tags, status, rankScore, publishedAt, releaseDate,
            badge, creatorName, creatorFollowers);
    }
}
