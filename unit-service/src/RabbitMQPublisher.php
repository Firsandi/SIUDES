<?php

declare(strict_types=1);

namespace UnitService;

use RuntimeException;

final class RabbitMQPublisher
{
    private const EXCHANGE_NAME = 'siudes.events';
    private const EXCHANGE_TYPE = 'topic';
    private const ROUTING_KEY = 'usage.recorded';
    private const FRAME_METHOD = 1;
    private const FRAME_HEADER = 2;
    private const FRAME_BODY = 3;
    private const FRAME_HEARTBEAT = 8;
    private const FRAME_END = "\xCE";

    /**
     * Publish a persistent usage.recorded event to RabbitMQ over AMQP 0-9-1
     * using native PHP TCP stream sockets and publisher confirms.
     *
     * @param array<string, mixed> $payload
     */
    public static function publishUsageRecorded(array $payload): void
    {
        $host = getenv('RABBITMQ_HOST') ?: 'rabbitmq';
        $port = (int) (getenv('RABBITMQ_PORT') ?: '5672');
        $user = getenv('RABBITMQ_USER') ?: 'siudes';
        $pass = getenv('RABBITMQ_PASS') ?: 'siudes123';

        $json = json_encode($payload, JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);

        $errno = 0;
        $errstr = '';
        $socket = @stream_socket_client(
            sprintf('tcp://%s:%d', $host, $port),
            $errno,
            $errstr,
            5.0
        );

        if (!is_resource($socket)) {
            throw new RuntimeException(sprintf('RabbitMQ connection failed (%d): %s', $errno, $errstr));
        }

        stream_set_timeout($socket, 5);

        try {
            // 1. Protocol header
            self::writeAll($socket, "AMQP\x00\x00\x09\x01");

            // 2. Connection.Start -> Connection.StartOk
            self::expectMethod($socket, 0, 10, 10);
            $startOk = self::packTable([])
                . self::packShortStr('PLAIN')
                . self::packLongStr("\x00" . $user . "\x00" . $pass)
                . self::packShortStr('en_US');
            self::sendMethod($socket, 0, 10, 11, $startOk);

            // 3. Connection.Tune -> Connection.TuneOk
            $tuneFrame = self::expectMethod($socket, 0, 10, 30);
            $tuneData = unpack('nchannel_max/Nframe_max/nheartbeat', substr($tuneFrame['payload'], 4));
            $channelMax = (int) ($tuneData['channel_max'] ?? 2047);
            $frameMax = (int) ($tuneData['frame_max'] ?? 131072);
            self::sendMethod($socket, 0, 10, 31, pack('nNn', $channelMax, $frameMax, 0));

            // 4. Connection.Open -> Connection.OpenOk
            self::sendMethod(
                $socket,
                0,
                10,
                40,
                self::packShortStr('/') . self::packShortStr('') . pack('C', 0)
            );
            self::expectMethod($socket, 0, 10, 41);

            // 5. Channel.Open -> Channel.OpenOk
            $channel = 1;
            self::sendMethod($socket, $channel, 20, 10, self::packShortStr(''));
            self::expectMethod($socket, $channel, 20, 11);

            // 6. Exchange.Declare (siudes.events, topic, durable=true) -> DeclareOk
            $declarePayload = pack('n', 0)
                . self::packShortStr(self::EXCHANGE_NAME)
                . self::packShortStr(self::EXCHANGE_TYPE)
                . pack('C', 0x02) // passive=0, durable=1, auto_delete=0, internal=0, nowait=0
                . self::packTable([]);
            self::sendMethod($socket, $channel, 40, 10, $declarePayload);
            self::expectMethod($socket, $channel, 40, 11);

            // 7. Confirm.Select -> Confirm.SelectOk
            self::sendMethod($socket, $channel, 85, 10, pack('C', 0));
            self::expectMethod($socket, $channel, 85, 11);

            // 8. Basic.Publish (METHOD + HEADER + BODY)
            $publishPayload = pack('n', 0)
                . self::packShortStr(self::EXCHANGE_NAME)
                . self::packShortStr(self::ROUTING_KEY)
                . pack('C', 0);
            self::sendMethod($socket, $channel, 60, 40, $publishPayload);

            // Content header: class_id=60, weight=0, body_size, flags=0x8800 (content-type + delivery-mode)
            $bodySize = strlen($json);
            $headerPayload = pack('nnJ', 60, 0, $bodySize)
                . pack('n', 0x8800)
                . self::packShortStr('application/json')
                . pack('C', 2); // persistent delivery_mode = 2
            self::sendFrame($socket, self::FRAME_HEADER, $channel, $headerPayload);

            // Content body
            self::sendFrame($socket, self::FRAME_BODY, $channel, $json);

            // 9. Wait for publisher confirm (Basic.Ack = 60,80 or Basic.Nack = 60,120)
            while (true) {
                $frame = self::readFrame($socket);
                if ($frame['type'] === self::FRAME_HEARTBEAT) {
                    continue;
                }
                if ($frame['type'] !== self::FRAME_METHOD || $frame['channel'] !== $channel) {
                    continue;
                }
                $ids = unpack('nclass/nmethod', substr($frame['payload'], 0, 4));
                if ($ids['class'] === 60 && $ids['method'] === 80) {
                    break;
                }
                if ($ids['class'] === 60 && $ids['method'] === 120) {
                    throw new RuntimeException('RabbitMQ broker rejected message (Basic.Nack)');
                }
                if ($ids['class'] === 20 && $ids['method'] === 40) {
                    throw new RuntimeException('RabbitMQ channel closed by broker');
                }
            }

            // 10. Graceful Channel.Close & Connection.Close
            self::sendMethod($socket, $channel, 20, 40, pack('n', 200) . self::packShortStr('OK') . pack('nn', 0, 0));
            self::expectMethod($socket, $channel, 20, 41);

            self::sendMethod($socket, 0, 10, 50, pack('n', 200) . self::packShortStr('OK') . pack('nn', 0, 0));
            self::expectMethod($socket, 0, 10, 51);
        } finally {
            @fclose($socket);
        }
    }

    private static function packShortStr(string $value): string
    {
        return pack('C', strlen($value)) . $value;
    }

    private static function packLongStr(string $value): string
    {
        return pack('N', strlen($value)) . $value;
    }

    /**
     * @param array<string, mixed> $table
     */
    private static function packTable(array $table): string
    {
        return pack('N', 0);
    }

    /**
     * @param resource $socket
     */
    private static function sendMethod($socket, int $channel, int $classId, int $methodId, string $args): void
    {
        self::sendFrame($socket, self::FRAME_METHOD, $channel, pack('nn', $classId, $methodId) . $args);
    }

    /**
     * @param resource $socket
     */
    private static function sendFrame($socket, int $type, int $channel, string $payload): void
    {
        $frame = pack('CnN', $type, $channel, strlen($payload)) . $payload . self::FRAME_END;
        self::writeAll($socket, $frame);
    }

    /**
     * @param resource $socket
     */
    private static function writeAll($socket, string $data): void
    {
        $total = strlen($data);
        $written = 0;
        while ($written < $total) {
            $bytes = @fwrite($socket, substr($data, $written));
            if ($bytes === false || $bytes === 0) {
                throw new RuntimeException('Failed writing to RabbitMQ socket');
            }
            $written += $bytes;
        }
    }

    /**
     * @param resource $socket
     */
    private static function readExact($socket, int $length): string
    {
        $buffer = '';
        while (strlen($buffer) < $length) {
            $chunk = @fread($socket, $length - strlen($buffer));
            if ($chunk === false || $chunk === '') {
                $meta = stream_get_meta_data($socket);
                if (!empty($meta['timed_out'])) {
                    throw new RuntimeException('RabbitMQ socket read timed out');
                }
                throw new RuntimeException('Unexpected EOF reading from RabbitMQ socket');
            }
            $buffer .= $chunk;
        }

        return $buffer;
    }

    /**
     * @param resource $socket
     * @return array{type: int, channel: int, payload: string}
     */
    private static function readFrame($socket): array
    {
        $header = self::readExact($socket, 7);
        $meta = unpack('Ctype/nchannel/Nsize', $header);
        $size = (int) $meta['size'];
        $payload = $size > 0 ? self::readExact($socket, $size) : '';
        $end = self::readExact($socket, 1);

        if ($end !== self::FRAME_END) {
            throw new RuntimeException('Invalid AMQP frame end marker');
        }

        return [
            'type' => (int) $meta['type'],
            'channel' => (int) $meta['channel'],
            'payload' => $payload,
        ];
    }

    /**
     * @param resource $socket
     * @return array{type: int, channel: int, payload: string}
     */
    private static function expectMethod($socket, int $channel, int $expectedClass, int $expectedMethod): array
    {
        while (true) {
            $frame = self::readFrame($socket);
            if ($frame['type'] === self::FRAME_HEARTBEAT) {
                continue;
            }
            if ($frame['type'] !== self::FRAME_METHOD || $frame['channel'] !== $channel) {
                continue;
            }
            $ids = unpack('nclass/nmethod', substr($frame['payload'], 0, 4));
            if ($ids['class'] === $expectedClass && $ids['method'] === $expectedMethod) {
                return $frame;
            }
            if ($ids['class'] === 10 && $ids['method'] === 50) {
                throw new RuntimeException('RabbitMQ connection closed by broker');
            }
            if ($ids['class'] === 20 && $ids['method'] === 40) {
                throw new RuntimeException('RabbitMQ channel closed by broker');
            }
        }
    }
}
