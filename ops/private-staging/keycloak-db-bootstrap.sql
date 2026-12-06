\set ON_ERROR_STOP on
-- Separate PostgreSQL cluster/volume/network for Keycloak, not the API's cluster.
-- Run once as the dedicated cluster administrator on postgres, not on production.
CREATE ROLE support_oidc_stage NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE DATABASE support_oidc_stage OWNER support_oidc_stage;
REVOKE ALL ON DATABASE support_oidc_stage FROM PUBLIC;
REVOKE CONNECT ON DATABASE postgres FROM PUBLIC;
REVOKE CONNECT ON DATABASE template1 FROM PUBLIC;
\connect support_oidc_stage
REVOKE ALL ON SCHEMA public FROM PUBLIC;
