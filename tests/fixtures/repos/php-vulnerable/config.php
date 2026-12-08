<?php
// Fixture: credenciais hardcoded para teste do golden scenario secrets-hardcoded-001.
// Valores falsos, sem uso real.

$db_host = "127.0.0.1";
$db_user = "app";
$db_password = "Pr0d-Pa55w0rd-2026-fake";
$stripe_secret = "sk_test_51Hfakefakefakefakefake0000";

$pdo = new PDO("mysql:host=$db_host;dbname=shop", $db_user, $db_password);

function get_setting($pdo, $name) {
    $stmt = $pdo->query("SELECT value FROM settings WHERE name = '" . $name . "'");
    return $stmt->fetchColumn();
}
