-- Two restricted users run all generated SQL. Neither is granted access to files, URLs or
-- other servers.
-- Users are never recreated, because that would drop their access to other workloads' databases.

CREATE USER IF NOT EXISTS builder;
ALTER USER builder IDENTIFIED BY '{{builder_password}}';
GRANT SELECT ON {{source}}.* TO builder;
GRANT SELECT ON {{practice}}.* TO builder;
GRANT SELECT, INSERT, CREATE TABLE, DROP TABLE, ALTER, OPTIMIZE ON {{scratch}}.* TO builder;
GRANT SELECT ON system.parts TO builder;
GRANT SELECT ON system.tables TO builder;
GRANT SELECT ON system.columns TO builder;
GRANT TABLE ENGINE ON MergeTree TO builder;

-- The LLM asks its questions as this user. CHANGEABLE_IN_READONLY lets our code run them with the
-- same threads and caches as real measurements. Every other setting is locked.
CREATE SETTINGS PROFILE OR REPLACE explorer_limits SETTINGS
    readonly = 1,
    max_execution_time = 30,
    max_memory_usage = 4000000000,
    max_result_rows = 200,
    result_overflow_mode = 'break',
    max_threads CHANGEABLE_IN_READONLY,
    use_query_cache = 0 CHANGEABLE_IN_READONLY,
    use_query_condition_cache = 0 CHANGEABLE_IN_READONLY,
    use_uncompressed_cache = 0 CHANGEABLE_IN_READONLY;
CREATE USER IF NOT EXISTS explorer;
ALTER USER explorer IDENTIFIED BY '{{explorer_password}}'
    SETTINGS PROFILE 'explorer_limits';
GRANT SELECT ON {{source}}.* TO explorer;
-- It can read ClickHouse's own tables, including the logs, which are wiped before each run. The table
-- `errors` cannot be wiped and keeps messages from earlier runs, so it is hidden.
GRANT SELECT ON system.* TO explorer;
REVOKE SELECT ON system.errors FROM explorer;
