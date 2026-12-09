<?php

declare(strict_types=1);

namespace UnitService;

final class Auth
{
    public const ALLOWED_ROLES = ['ADMIN_UNIT', 'KASIR', 'KEPALA_DESA'];

    /**
     * Validate X-User-Role header against allowed roles.
     * Terminates request with 401 or 403 JSON envelope on failure.
     */
    public static function requireRole(array $allowedRoles): string
    {
        $rawRole = $_SERVER['HTTP_X_USER_ROLE'] ?? '';
        $role = strtoupper(trim($rawRole));

        if ($role === '') {
            self::sendError(401, 'UNAUTHORIZED', 'Header X-User-Role wajib disertakan');
        }

        if (!in_array($role, self::ALLOWED_ROLES, true) || !in_array($role, $allowedRoles, true)) {
            self::sendError(403, 'FORBIDDEN', 'Role tidak memiliki akses ke endpoint ini');
        }

        return $role;
    }

    private static function sendError(int $statusCode, string $code, string $message): never
    {
        http_response_code($statusCode);
        echo json_encode([
            'success' => false,
            'data' => null,
            'error' => [
                'code' => $code,
                'message' => $message,
            ],
        ]);
        exit;
    }
}
