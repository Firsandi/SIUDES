<?php

declare(strict_types=1);

require_once __DIR__ . '/../src/Database.php';

use UnitService\Database;

function runMigrations(): void
{
    $pdo = Database::connect();

    $sql = <<<'SQL'
CREATE TABLE IF NOT EXISTS unit_tariffs (
    id BIGSERIAL PRIMARY KEY,
    unit_type VARCHAR(32) NOT NULL UNIQUE,
    unit_name VARCHAR(100) NOT NULL,
    tariff_rate NUMERIC(14, 2) NOT NULL,
    unit_measure VARCHAR(32) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS customers (
    id BIGSERIAL PRIMARY KEY,
    customer_code VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    address TEXT NOT NULL,
    phone VARCHAR(32) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS usage_records (
    id BIGSERIAL PRIMARY KEY,
    event_id UUID NOT NULL UNIQUE,
    customer_id BIGINT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    unit_type VARCHAR(32) NOT NULL,
    usage_amount NUMERIC(10, 2) NOT NULL,
    tariff_rate NUMERIC(14, 2) NOT NULL,
    total_amount NUMERIC(14, 2) NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
SQL;

    $pdo->exec($sql);
}

if (PHP_SAPI === 'cli' && realpath($_SERVER['SCRIPT_FILENAME'] ?? '') === __FILE__) {
    runMigrations();
    echo "Migrations completed successfully for db_siudes_unit.\n";
}
