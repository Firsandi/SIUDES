<?php

declare(strict_types=1);

require_once __DIR__ . '/src/Database.php';
require_once __DIR__ . '/src/Auth.php';

use UnitService\Auth;
use UnitService\Database;

header('Content-Type: application/json');

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
$uri = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);

if ($method === 'GET' && ($uri === '/api/unit/health' || $uri === '/health')) {
    echo json_encode([
        'success' => true,
        'data' => [
            'status' => 'ok',
            'service' => 'unit-service',
        ],
        'error' => null,
    ]);
    exit;
}

if ($method === 'GET' && $uri === '/api/unit/master') {
    Auth::requireRole(Auth::ALLOWED_ROLES);

    try {
        $pdo = Database::connect();

        $tariffRows = $pdo->query(
            'SELECT id, unit_type, unit_name, tariff_rate, unit_measure
             FROM unit_tariffs
             ORDER BY id ASC'
        )->fetchAll();

        $tariffs = array_map(static function (array $row): array {
            return [
                'id' => (int) $row['id'],
                'unit_type' => $row['unit_type'],
                'unit_name' => $row['unit_name'],
                'tariff_rate' => (float) $row['tariff_rate'],
                'unit_measure' => $row['unit_measure'],
            ];
        }, $tariffRows);

        $customerRows = $pdo->query(
            'SELECT id, customer_code, name, address, phone
             FROM customers
             ORDER BY customer_code ASC'
        )->fetchAll();

        $customers = array_map(static function (array $row): array {
            return [
                'id' => (int) $row['id'],
                'customer_code' => $row['customer_code'],
                'name' => $row['name'],
                'address' => $row['address'],
                'phone' => $row['phone'],
            ];
        }, $customerRows);

        echo json_encode([
            'success' => true,
            'data' => [
                'tariffs' => $tariffs,
                'customers' => $customers,
            ],
            'error' => null,
        ]);
        exit;
    } catch (Throwable $e) {
        http_response_code(500);
        echo json_encode([
            'success' => false,
            'data' => null,
            'error' => [
                'code' => 'INTERNAL_ERROR',
                'message' => 'Gagal mengambil data master unit',
            ],
        ]);
        exit;
    }
}

http_response_code(404);
echo json_encode([
    'success' => false,
    'data' => null,
    'error' => [
        'code' => 'NOT_FOUND',
        'message' => 'Endpoint not found',
    ],
]);
