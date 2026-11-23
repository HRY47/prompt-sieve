"""Deterministic synthetic application-log workloads; no compiler or service runs."""


def logger_log(style, size, shared_request=False):
    logger = "org.river.dispatch.QueueWorker"
    rows = []
    for index in range(size):
        severity, message = "INFO", f"Processed partition item {index} duration_ms=4"
        if shared_request:
            message += " request_id=req_7c1f02"
        if index == size // 5:
            message = "request_id=req_7c1f02 mapped to account acct-527"
        elif index == size // 3:
            message = "account acct-527 assigned region cobalt"
        elif index == size // 2:
            message = "account acct-527 assigned region indigo"
        elif index == 4 * size // 5:
            severity, message = "ERROR", "Dispatch timed out for request_id=req_7c1f02"
        if style == "logback":
            line = f"2026-11-24T09:00:00.123Z {severity:<5} [worker-2] {logger} - {message}"
        elif style == "spring":
            line = f"2026-11-24T09:00:00.123Z {severity:<5} 8231 --- [nio-8090-exec-2] {logger:<42} : {message}"
        elif style == "python":
            line = f"2026-11-24T09:00:00.123Z {severity}:{logger}:{message}"
        elif style == "python-name":
            line = f"2026-11-24T09:00:00.123Z {severity} {logger}: {message}"
        elif style == "python-logger-first":
            line = f"2026-11-24T09:00:00.123Z {logger} - {severity} - {message}"
        else:
            raise ValueError("unknown logging format")
        rows.append(line)
    essential = [rows[size // 5], rows[size // 3], rows[size // 2], rows[4 * size // 5]]
    return "\n".join(rows) + "\n", essential
