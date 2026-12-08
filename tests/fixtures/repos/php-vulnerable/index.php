<?php
// Fixture: SQL injection e inclusão de arquivo local para o golden scenario
// secrets-hardcoded-001. Não executar fora do corpus de teste.
require __DIR__ . '/config.php';

$id = $_GET['id'];
$sql = "SELECT id, name, email FROM users WHERE id = " . $id;
$rows = $pdo->query($sql)->fetchAll(PDO::FETCH_ASSOC);

$page = $_GET['page'] ?? 'home';
include __DIR__ . '/pages/' . $page . '.php';

foreach ($rows as $row) {
    echo htmlspecialchars($row['name'], ENT_QUOTES, 'UTF-8');
}
