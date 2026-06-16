package com.streamflex.backend.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

public record UpdateProfileRequest(
    @NotBlank(message = "昵称不能为空")
    @Size(min = 2, max = 24, message = "昵称长度需要在 2 到 24 个字符之间")
    String nickname,
    @Pattern(regexp = "^1\\d{10}$", message = "请输入 11 位手机号")
    String phone,
    @Size(max = 3000000, message = "头像文件过大，请重新选择")
    String avatarUrl
) {
}
