"""Lote de comprobación en la base elegida. No abre conexiones ni confirma DDL."""

import secrets
from pathlib import Path


def ensayo():
    """Entregar solo por stdin a una conexión dedicada con sqlcmd -b -x."""
    root = Path(__file__).resolve().parent
    key, password = ("Az9_" + secrets.token_hex(24) for _ in range(2))
    suffix = secrets.token_hex(8)
    reader = "PruebaLector_" + suffix
    cert = "PruebaFirma_" + suffix
    grant = "PruebaPermiso_" + suffix
    modules = []
    calls = []
    for name, file in (("Resumen", "mssql.sql"), ("Recursos", "mssql-recursos.sql")):
        proc = "dbo.Prueba" + name + "_" + suffix
        body = (root / file).read_text().replace("'", "''")
        modules.append(f"""
        EXEC(N'CREATE PROCEDURE {proc} AS BEGIN SET NOCOUNT ON;
        {body}
        END');
        ADD SIGNATURE TO OBJECT::{proc} BY CERTIFICATE {cert} WITH PASSWORD='{key}';
        GRANT EXECUTE ON OBJECT::{proc} TO {reader};
        """)
        calls.append(f"EXEC {proc};")
    return f"""
SET NOCOUNT ON;
SET LOCK_TIMEOUT 1000;
SET DEADLOCK_PRIORITY LOW;
SET XACT_ABORT ON;
IF @@TRANCOUNT <> 0 OR DB_ID() <= 4 OR CONVERT(int,SERVERPROPERTY('ProductMajorVersion')) <> 17
    THROW 51000, 'Se requiere una base de usuario de SQL Server 2025 y una sesión nueva', 1;
BEGIN TRY
    BEGIN TRANSACTION;
    CREATE LOGIN {reader} WITH PASSWORD='{password}';
    ALTER LOGIN {reader} DISABLE;
    CREATE USER {reader} FOR LOGIN {reader};
    CREATE CERTIFICATE {cert} ENCRYPTION BY PASSWORD='{key}' WITH SUBJECT='Ensayo de agregados';
    DECLARE @cert varchar(max)=CONVERT(varchar(max),CERTENCODED(CERT_ID('{cert}')),1);
    EXEC ('USE master; CREATE CERTIFICATE {cert} FROM BINARY = '+@cert);
    EXEC ('USE master; CREATE LOGIN {grant} FROM CERTIFICATE {cert};
           GRANT VIEW SERVER PERFORMANCE STATE TO {grant};');
    {"".join(modules)}
    ALTER CERTIFICATE {cert} REMOVE PRIVATE KEY;
    EXECUTE AS LOGIN = '{reader}';
    IF ISNULL(HAS_PERMS_BY_NAME(NULL,NULL,'VIEW SERVER PERFORMANCE STATE'),1) <> 0
        THROW 51001, 'Permisos directos inesperados', 1;
    {"".join(calls)}
    REVERT;
    ROLLBACK TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
IF @@TRANCOUNT <> 0 OR SUSER_ID('{reader}') IS NOT NULL OR SUSER_ID('{grant}') IS NOT NULL
    OR USER_ID('{reader}') IS NOT NULL OR CERT_ID('{cert}') IS NOT NULL
    OR EXISTS (SELECT 1 FROM master.sys.certificates WHERE name='{cert}')
    OR EXISTS (SELECT 1 FROM sys.procedures WHERE RIGHT(name,16)='{suffix}')
    THROW 51002, 'Revisar la reversión', 1;
SELECT 'Revertido';
"""
