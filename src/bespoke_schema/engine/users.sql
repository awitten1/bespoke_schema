-- Two restricted users run all generated SQL. Neither is granted access to files, URLs or
-- other servers. Neither can read system.query_log, which would reveal test parameters.
-- Users are never recreated, because that would drop their access to other workloads' databases.

CREATE USER IF NOT EXISTS builder;
ALTER USER builder IDENTIFIED BY '{{builder_password}}';
GRANT SELECT ON {{source}}.* TO builder;
GRANT SELECT, INSERT, CREATE TABLE, DROP TABLE, ALTER, OPTIMIZE ON {{scratch}}.* TO builder;
GRANT SELECT ON system.parts TO builder;
GRANT SELECT ON system.tables TO builder;
GRANT SELECT ON system.columns TO builder;
GRANT TABLE ENGINE ON MergeTree TO builder;

-- The LLM asks its questions as this user.
CREATE SETTINGS PROFILE OR REPLACE explorer_limits SETTINGS
    readonly = 1,
    max_execution_time = 30,
    max_memory_usage = 4000000000,
    max_result_rows = 200,
    result_overflow_mode = 'break';
CREATE USER IF NOT EXISTS explorer;
ALTER USER explorer IDENTIFIED BY '{{explorer_password}}'
    SETTINGS PROFILE 'explorer_limits';
GRANT SELECT ON {{source}}.* TO explorer;
GRANT SELECT ON system.columns TO explorer;
GRANT SELECT ON system.tables TO explorer;
GRANT SELECT ON system.parts_columns TO explorer;
