-- Initialize database with extensions and base schema
-- This script runs automatically on first PostgreSQL startup

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "btree_gin";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Create application user (if not exists)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'hermes') THEN
        CREATE ROLE hermes WITH LOGIN PASSWORD 'hermes_secure_pass';
    END IF;
END $$;

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE hermes TO hermes;
GRANT ALL ON SCHEMA public TO hermes;

-- Create schemas if needed
CREATE SCHEMA IF NOT EXISTS hermes;
GRANT ALL ON SCHEMA hermes TO hermes;

-- Set default privileges
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO hermes;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO hermes;
ALTER DEFAULT PRIVILEGES IN SCHEMA hermes GRANT ALL ON TABLES TO hermes;
ALTER DEFAULT PRIVILEGES IN SCHEMA hermes GRANT ALL ON SEQUENCES TO hermes;

-- Set search path
ALTER DATABASE hermes SET search_path TO public, hermes;

-- Enable pg_stat_statements tracking
ALTER SYSTEM SET pg_stat_statements.track = 'all';
ALTER SYSTEM SET pg_stat_statements.max = 10000;
ALTER SYSTEM SET track_io_timing = on;
ALTER SYSTEM SET track_functions = 'all';

-- Reload configuration
SELECT pg_reload_conf();