"""Lotes de SQL para una sola base. El ensayo siempre se revierte."""

import re
import secrets
from pathlib import Path


def ensayo():
    """Entregar solo por stdin a una conexión dedicada con sqlcmd -b -x."""
    return _batch(secrets.token_hex(8), "Az9_" + secrets.token_hex(24), False)


def alta(suffix, password):
    """Solo para un alta explícita. El sufijo privado identifica los objetos de la instalación."""
    if not re.fullmatch("[a-f0-9]{16}", suffix) or not re.fullmatch("Az9_[a-f0-9]{48}", password):
        raise ValueError("Credencial de instalación")
    return _batch(suffix, password, True)


def _batch(suffix, password, install):
    root = Path(__file__).resolve().parent
    key = "Az9_" + secrets.token_hex(24)
    prefix = "Homelab" if install else "Prueba"
    reader = prefix + "Lector_" + suffix
    cert = prefix + "Firma_" + suffix
    grant = prefix + "Permiso_" + suffix
    modules = []
    calls = []
    for name, file in (("Resumen", "mssql.sql"), ("Recursos", "mssql-recursos.sql")):
        proc = "dbo." + name + "Observabilidad" if install else "dbo.Prueba" + name + "_" + suffix
        body = (root / file).read_text().replace("'", "''")
        modules.append(f"""
        EXEC(N'CREATE PROCEDURE {proc} AS BEGIN SET NOCOUNT ON;
        {body}
        END');
        ADD SIGNATURE TO OBJECT::{proc} BY CERTIFICATE {cert} WITH PASSWORD='{key}';
        GRANT EXECUTE ON OBJECT::{proc} TO {reader};
        """)
        calls.append(f"EXEC {proc};")
    finish = (
        f"""
    DECLARE @quoted nvarchar(258)=QUOTENAME(DB_NAME());
    EXEC ('ALTER LOGIN {reader} WITH DEFAULT_DATABASE = '+@quoted);
    ALTER LOGIN {reader} ENABLE;
    COMMIT TRANSACTION;
    """
        if install
        else "ROLLBACK TRANSACTION;"
    )
    verify = (
        "SELECT 'Instalado';"
        if install
        else f"""
IF @@TRANCOUNT <> 0 OR SUSER_ID('{reader}') IS NOT NULL OR SUSER_ID('{grant}') IS NOT NULL
    OR USER_ID('{reader}') IS NOT NULL OR CERT_ID('{cert}') IS NOT NULL
    OR EXISTS (SELECT 1 FROM master.sys.certificates WHERE name='{cert}')
    OR EXISTS (SELECT 1 FROM sys.procedures WHERE RIGHT(name,16)='{suffix}')
    THROW 51002, 'Revisar la reversión', 1;
SELECT 'Revertido';
"""
    )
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
    {finish}
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
{verify}
"""


def baja(suffix):
    """Exige la identidad de la instalación y las dos firmas originales."""
    if not re.fullmatch("[a-f0-9]{16}", suffix):
        raise ValueError("Sufijo incorrecto")
    return f"""
SET XACT_ABORT ON;
SET LOCK_TIMEOUT 1000;
SET DEADLOCK_PRIORITY LOW;
IF @@TRANCOUNT<>0 OR DB_ID()<=4 THROW 51000, 'Base incorrecta', 1;
BEGIN TRANSACTION;
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name='HomelabLector_{suffix}'
               AND sid=SUSER_SID('HomelabLector_{suffix}'))
OR (SELECT COUNT(*) FROM sys.crypt_properties p JOIN sys.certificates c ON c.thumbprint=p.thumbprint
    JOIN master.sys.certificates m ON m.thumbprint=c.thumbprint AND m.name COLLATE DATABASE_DEFAULT=c.name
    WHERE c.name='HomelabFirma_{suffix}' AND p.class=1 AND p.major_id IN
    (OBJECT_ID('dbo.ResumenObservabilidad'),OBJECT_ID('dbo.RecursosObservabilidad')))<>2
    THROW 51002, 'Verificar firmas e identidad antes de retirar', 1;
DROP PROCEDURE dbo.ResumenObservabilidad, dbo.RecursosObservabilidad;
DROP USER HomelabLector_{suffix};
DROP CERTIFICATE HomelabFirma_{suffix};
USE master;
DROP LOGIN HomelabLector_{suffix};
DROP LOGIN HomelabPermiso_{suffix};
DROP CERTIFICATE HomelabFirma_{suffix};
COMMIT TRANSACTION;
SELECT 'Retirado';
"""
