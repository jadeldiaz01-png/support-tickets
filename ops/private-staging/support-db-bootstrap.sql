\set ON_ERROR_STOP on
-- Run once on a newly initialized, dedicated Support staging PostgreSQL instance.
-- Do not run on a shared or production database. Connect explicitly to postgres
-- in maintenance/admin context. Both roles fail closed until activated with SCRAM.
CREATE ROLE support_stage_migrator NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE ROLE support_stage_runtime      NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE DATABASE support_stage OWNER support_stage_migrator;
REVOKE ALL ON DATABASE support_stage FROM PUBLIC;
GRANT CONNECT ON DATABASE support_stage TO support_stage_runtime;
\connect support_stage
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO support_stage_runtime;
REVOKE CONNECT ON DATABASE postgres FROM PUBLIC;
REVOKE CONNECT ON DATABASE template1 FROM PUBLIC;
