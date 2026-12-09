<?php

declare(strict_types=1);

require_once __DIR__ . '/src/Database.php';
require_once __DIR__ . '/src/Auth.php';
require_once __DIR__ . '/src/RabbitMQPublisher.php';

use UnitService\Auth;
use UnitService\Database;
use UnitService\RabbitMQPublisher;

header('Content-Type: application/json');

function sendJson(int $statusCode, array $payload): never
{
    http_response_code($statusCode);
    echo json_encode($payload, JSON_UNESCAPED_SLASHES);
    exit;
}

function sendError(int $statusCode, string $code, string $message): never
{
    sendJson($statusCode, [
        'success' => false,
        'data' => null,
        'error' => [
            'code' => $code,
            'message' => $message,
        ],
    ]);
}

function generateUuidV4(): string
{
    $bytes = random_bytes(16);
    $bytes[6] = chr((ord($bytes[6]) & 0x0f) | 0x40);
    $bytes[8] = chr((ord($bytes[8]) & 0x3f) | 0x80);

    return vsprintf('%s%s-%s-%s-%s-%s%s%s', str_split(bin2hex($bytes), 4));
}

function formatCents(int $cents): string
{
    return number_format($cents / 100, 2, '.', '');
}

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
        sendError(500, 'INTERNAL_ERROR', 'Gagal mengambil data master unit');
    }
}

if ($method === 'POST' && $uri === '/api/unit/usage') {
    Auth::requireRole(['ADMIN_UNIT']);

    $rawBody = file_get_contents('php://input');
    $body = json_decode($rawBody ?: '', true);
    if (!is_array($body)) {
        sendError(422, 'VALIDATION_ERROR', 'Payload JSON tidak valid');
    }

    $customerCode = isset($body['customer_code']) && is_string($body['customer_code'])
        ? strtoupper(trim($body['customer_code']))
        : '';
    $unitType = isset($body['unit_type']) && is_string($body['unit_type'])
        ? strtoupper(trim($body['unit_type']))
        : '';
    $rawUsageAmount = $body['usage_amount'] ?? null;

    if ($customerCode === '') {
        sendError(422, 'VALIDATION_ERROR', 'customer_code wajib diisi');
    }

    if (!in_array($unitType, ['AIR', 'SAMPAH', 'ALSINTAN'], true)) {
        sendError(422, 'VALIDATION_ERROR', 'unit_type harus AIR, SAMPAH, atau ALSINTAN');
    }

    if ((!is_int($rawUsageAmount) && !is_float($rawUsageAmount) && !is_string($rawUsageAmount)) || !is_numeric($rawUsageAmount)) {
        sendError(422, 'VALIDATION_ERROR', 'usage_amount harus berupa angka lebih dari 0');
    }

    $usageAmountRawStr = trim((string) $rawUsageAmount);
    if (!preg_match('/^\d+(\.\d+)?$/', $usageAmountRawStr) || (float) $usageAmountRawStr <= 0) {
        sendError(422, 'VALIDATION_ERROR', 'usage_amount harus lebih besar dari 0');
    }

    $usageCents = (int) round(((float) $usageAmountRawStr) * 100);
    if ($usageCents <= 0) {
        sendError(422, 'VALIDATION_ERROR', 'usage_amount harus lebih besar dari 0');
    }
    $usageAmountStr = formatCents($usageCents);

    $pdo = null;
    try {
        $pdo = Database::connect();

        $customerStmt = $pdo->prepare('SELECT id, customer_code FROM customers WHERE customer_code = :customer_code LIMIT 1');
        $customerStmt->execute(['customer_code' => $customerCode]);
        $customer = $customerStmt->fetch();
        if (!$customer) {
            sendError(404, 'CUSTOMER_NOT_FOUND', 'Pelanggan tidak ditemukan');
        }

        $tariffStmt = $pdo->prepare('SELECT unit_type, tariff_rate FROM unit_tariffs WHERE unit_type = :unit_type LIMIT 1');
        $tariffStmt->execute(['unit_type' => $unitType]);
        $tariff = $tariffStmt->fetch();
        if (!$tariff) {
            sendError(404, 'TARIFF_NOT_FOUND', 'Tarif unit tidak ditemukan');
        }

        $tariffCents = (int) round(((float) $tariff['tariff_rate']) * 100);
        $tariffRateStr = formatCents($tariffCents);
        $totalCents = (int) round(($usageCents * $tariffCents) / 100);
        $totalAmountStr = formatCents($totalCents);
        $eventId = generateUuidV4();
        $recordedAt = gmdate('Y-m-d\TH:i:s\Z');

        $pdo->beginTransaction();

        $insertStmt = $pdo->prepare(
            'INSERT INTO usage_records (event_id, customer_id, unit_type, usage_amount, tariff_rate, total_amount, recorded_at)
             VALUES (:event_id, :customer_id, :unit_type, :usage_amount, :tariff_rate, :total_amount, :recorded_at)'
        );
        $insertStmt->execute([
            'event_id' => $eventId,
            'customer_id' => (int) $customer['id'],
            'unit_type' => $unitType,
            'usage_amount' => $usageAmountStr,
            'tariff_rate' => $tariffRateStr,
            'total_amount' => $totalAmountStr,
            'recorded_at' => $recordedAt,
        ]);

        RabbitMQPublisher::publishUsageRecorded([
            'event_id' => $eventId,
            'unit_type' => $unitType,
            'customer_code' => $customerCode,
            'usage_amount' => (float) $usageAmountStr,
            'tariff_rate' => (float) $tariffRateStr,
            'recorded_at' => $recordedAt,
        ]);

        $pdo->commit();

        sendJson(201, [
            'success' => true,
            'data' => [
                'event_id' => $eventId,
                'customer_code' => $customerCode,
                'unit_type' => $unitType,
                'usage_amount' => (float) $usageAmountStr,
                'tariff_rate' => (float) $tariffRateStr,
                'total_amount' => (float) $totalAmountStr,
                'recorded_at' => $recordedAt,
            ],
            'error' => null,
        ]);
    } catch (Throwable $e) {
        if ($pdo !== null && $pdo->inTransaction()) {
            $pdo->rollBack();
        }
        sendError(500, 'INTERNAL_ERROR', 'Gagal mencatat pemakaian unit: ' . $e->getMessage());
    }
}

sendError(404, 'NOT_FOUND', 'Endpoint not found');
