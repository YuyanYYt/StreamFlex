package com.streamflex.backend.dto;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;

public record LoginRequest(
    @Email(message = "请输入正确的邮箱")
    @NotBlank(message = "邮箱不能为空")
    String email,
    @NotBlank(message = "密码不能为空")
    String password
) {
}
