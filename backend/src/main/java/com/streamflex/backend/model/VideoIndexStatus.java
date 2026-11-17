package com.streamflex.backend.model;

public enum VideoIndexStatus {
    QUEUED,
    RUNNING,
    READY,
    FAILED;

    public boolean isFinished() {
        return this == READY || this == FAILED;
    }
}
