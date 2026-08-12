package com.streamflex.backend;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication
@EnableScheduling
public class StreamFlexBackendApplication {

    public static void main(String[] args) {
        SpringApplication.run(StreamFlexBackendApplication.class, args);
    }
}
