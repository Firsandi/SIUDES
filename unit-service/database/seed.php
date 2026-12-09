<?php

declare(strict_types=1);

require_once __DIR__ . '/../src/Database.php';

use UnitService\Database;

function runSeeders(): void
{
    $pdo = Database::connect();

    $tariffs = [
        [
            'unit_type' => 'AIR',
            'unit_name' => 'Air Bersih',
            'tariff_rate' => '2500.00',
            'unit_measure' => 'm3',
        ],
        [
            'unit_type' => 'SAMPAH',
            'unit_name' => 'Pengelolaan Sampah',
            'tariff_rate' => '15000.00',
            'unit_measure' => 'bulan',
        ],
        [
            'unit_type' => 'ALSINTAN',
            'unit_name' => 'Sewa Alsintan',
            'tariff_rate' => '50000.00',
            'unit_measure' => 'jam',
        ],
    ];

    $customers = [
        [
            'customer_code' => 'PLG-001',
            'name' => 'Budi Santoso',
            'address' => 'Dusun Krajan RT 01',
            'phone' => '081234567001',
        ],
        [
            'customer_code' => 'PLG-002',
            'name' => 'Siti Aminah',
            'address' => 'Dusun Krajan RT 02',
            'phone' => '081234567002',
        ],
        [
            'customer_code' => 'PLG-003',
            'name' => 'Ahmad Fauzi',
            'address' => 'Dusun Timur RT 01',
            'phone' => '081234567003',
        ],
        [
            'customer_code' => 'PLG-004',
            'name' => 'Dewi Lestari',
            'address' => 'Dusun Barat RT 03',
            'phone' => '081234567004',
        ],
        [
            'customer_code' => 'PLG-005',
            'name' => 'Rudi Hartono',
            'address' => 'Dusun Selatan RT 02',
            'phone' => '081234567005',
        ],
    ];

    $pdo->beginTransaction();
    try {
        $tariffStmt = $pdo->prepare(
            'INSERT INTO unit_tariffs (unit_type, unit_name, tariff_rate, unit_measure)
             VALUES (:unit_type, :unit_name, :tariff_rate, :unit_measure)
             ON CONFLICT (unit_type) DO NOTHING'
        );

        foreach ($tariffs as $tariff) {
            $tariffStmt->execute($tariff);
        }

        $customerStmt = $pdo->prepare(
            'INSERT INTO customers (customer_code, name, address, phone)
             VALUES (:customer_code, :name, :address, :phone)
             ON CONFLICT (customer_code) DO NOTHING'
        );

        foreach ($customers as $customer) {
            $customerStmt->execute($customer);
        }

        $pdo->commit();
    } catch (Throwable $e) {
        if ($pdo->inTransaction()) {
            $pdo->rollBack();
        }
        throw $e;
    }
}

if (PHP_SAPI === 'cli' && realpath($_SERVER['SCRIPT_FILENAME'] ?? '') === __FILE__) {
    runSeeders();
    echo "Seeders completed successfully for db_siudes_unit.\n";
}
