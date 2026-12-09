package com.streamflex.backend.dto;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

public record RegisterRequest(
    @NotBlank(message = "昵称不能为空")
    @Size(min = 2, max = 24, message = "昵称长度需在 2 到 24 个字符之间")
    String nickname,
    @Email(message = "请输入正确的邮箱")
    @NotBlank(message = "邮箱不能为空")
    @Size(max = 190, message = "邮箱不能超过 190 个字符")
    String email,
    @NotBlank(message = "密码不能为空")
    @Size(min = 8, max = 32, message = "密码长度需在 8 到 32 个字符之间")
    String password,
    @Pattern(regexp = "^1\\d{10}$", message = "请输入 11 位手机号")
    String phone
) {
}
