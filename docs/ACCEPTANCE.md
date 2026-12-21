# ACCEPTANCE — 25 critérios do MVP

Rastreabilidade dos critérios de aceite (`PROJECT_SPEC.md` §6 / plano §17) para os testes
que os cobrem. O meta-teste `tests/acceptance/test_acceptance_map.py` valida que **todo**
teste citado aqui existe de fato, impedindo doc-rot.

Legenda: cada linha lista o(s) teste(s) dono(s) no formato `caminho::teste`.

| # | Critério | Teste(s) dono(s) |
|---|---|---|
| 1 | Contratos validam agentes e skills | `tests/unit/test_manifest.py::test_valid_agent_loads`, `tests/unit/test_manifest.py::test_skill_with_manifest`, `tests/unit/test_manifest.py::test_agent_rejects_unknown_key`, `tests/unit/test_manifest.py::test_invalid_id_pattern`, `tests/unit/test_manifest.py::test_agent_category_parses`, `tests/unit/test_manifest.py::test_agent_invalid_category_rejected` |
| 2 | Skill drop-in descoberta | `tests/unit/test_manifest.py::test_drop_in_skill_is_inferred` |
| 3 | Skill sem manifesto recebe metadados sem tocar origem | `tests/unit/test_manifest.py::test_drop_in_skill_is_inferred`, `tests/unit/test_snapshot.py::test_source_is_never_modified` |
| 4 | Agente local de `agent.yaml`+`PROMPT.md` | `tests/integration/test_phase1.py::test_agent_add_list_enable` |
| 5 | Instalar/ativar/remover independentes; perfil é a fonte única de `enabled` (enable/disable ⇒ `validate`/`doctor`/`list`/`install`/host concordam; store não guarda `enabled`) | `tests/integration/test_phase4.py::test_disable_then_remove_skill`, `tests/integration/test_phase4.py::test_remove_referenced_skill_conflicts_without_force`, `tests/integration/test_profile_enabled_source.py::test_enable_writes_profile_not_store`, `tests/integration/test_profile_enabled_source.py::test_disable_flips_profile_toggle`, `tests/integration/test_profile_enabled_source.py::test_legacy_store_enabled_is_ignored`, `tests/integration/test_profile_enabled_source.py::test_list_json_enabled_follows_profile`, `tests/integration/test_profile_enabled_source.py::test_install_requires_profile_enabled_and_snapshot`, `tests/integration/test_profile_enabled_source.py::test_enabled_source_agreement` |
| 6 | Skill em múltiplos agentes | `tests/acceptance/test_acceptance.py::test_criterion_06_skill_assigned_to_multiple_agents` |
| 7 | `skill list --agent` atribuídas e candidatas | `tests/integration/test_phase2.py::test_skill_list_agent_candidate_then_assigned` |
| 8 | Scanner audita skill e agente | `tests/security/test_agent_rules.py::test_broad_capabilities`, `tests/security/test_agent_rules.py::test_write_tool_is_wide`, `tests/security/test_rules.py::test_rule_positive` |
| 9 | Resumo obrigatório + modo strict; severidade de `delegates_to` (desconhecido fatal, desabilitado aviso, `--strict` escala); allowlist efetiva = `declared ∩ enabled ∩ materialized` | `tests/unit/test_scanner.py::test_strict_turns_medium_into_approval_required`, `tests/integration/test_phase3.py::test_add_then_enable_high_is_blocked_under_strict_project`, `tests/integration/test_profile_enabled_source.py::test_delegates_to_unknown_is_fatal`, `tests/integration/test_profile_enabled_source.py::test_delegates_to_known_disabled_is_warning`, `tests/integration/test_profile_enabled_source.py::test_delegates_to_disabled_strict_is_fatal`, `tests/integration/test_delegation_effective.py::test_stock_starter_allowlist_and_deny_order`, `tests/integration/test_delegation_effective.py::test_enable_and_disable_change_allowlist`, `tests/integration/test_delegation_effective.py::test_all_delegates_disabled_emits_empty_allowlist`, `tests/integration/test_delegation_effective.py::test_validate_warns_non_fatally_and_strict_fails` |
| 10 | `.gaara/` ilegível sem trust; trust não aprova | `tests/unit/test_trust.py::test_project_untrusted_by_default`, `tests/unit/test_trust.py::test_trust_does_not_approve_components` |
| 11 | Projeto só endurece a política | `tests/integration/test_phase2.py::test_project_policy_relaxation_is_rejected_monotonically`, `tests/unit/test_policy.py::test_merge_is_most_restrictive_and_reports_relaxations` |
| 12 | Symlink/traversal/especiais rejeitados | `tests/unit/test_snapshot.py::test_symlink_rejected`, `tests/unit/test_snapshot.py::test_hardlink_rejected`, `tests/unit/test_manifest.py::test_agent_prompt_cannot_escape` |
| 13 | Host recebe exatamente o snapshot auditado | `tests/integration/test_phase3.py::test_audit_uses_snapshot_manifest_not_live_source`, `tests/integration/test_slice.py::test_refresh_invalidates_approval_when_content_changes` |
| 14 | `doctor` detecta drift + divergência perfil↔store↔host + estima contexto | `tests/integration/test_phase5.py::test_doctor_host_reports_drift`, `tests/integration/test_phase4.py::test_doctor_context_prints_approximate_estimate`, `tests/integration/test_migrate_refresh_doctor.py::test_doctor_consistent_reports_zero`, `tests/integration/test_migrate_refresh_doctor.py::test_doctor_enabled_without_snapshot_is_divergence`, `tests/integration/test_migrate_refresh_doctor.py::test_doctor_stale_shipped_profile_warns` |
| 15 | Dry-run não escreve; uninstall preserva editado; `migrate` dry-run/backup/idempotente | `tests/acceptance/test_acceptance.py::test_criterion_15_dry_run_writes_nothing`, `tests/integration/test_phase5.py::test_uninstall_removes_managed_and_preserves_modified`, `tests/integration/test_migrate_refresh_doctor.py::test_migrate_dry_run_shows_diff_without_writing`, `tests/integration/test_migrate_refresh_doctor.py::test_migrate_yes_enables_backs_up_and_strips_store`, `tests/integration/test_migrate_refresh_doctor.py::test_migrate_is_idempotent` |
| 16 | Versão de OpenCode fixada + contrato | `tests/integration/test_opencode_contract.py::test_agent_artifact_contract`, `tests/acceptance/test_acceptance.py::test_criterion_16_pinned_opencode_version`, `tests/integration/test_agent_permissions_contract.py::test_edit_rules`, `tests/integration/test_agent_permissions_contract.py::test_subagent_rules` |
| 17 | Escopo por agente documentado (não isolamento) | `tests/acceptance/test_acceptance.py::test_criterion_17_scope_documented_not_isolation` |
| 18 | Starter pack coerente (10 agents + 10 skills `g-*`, sem órfão; inalterado pela adição de `architect`/`git-manager`) e equipes oficiais copiáveis (`basic-team`, `development-team`, `full-stack-team`, `security-audit-team`, mais o legado `starter`), só referenciando agentes do catálogo; `gaara team apply` e `gaara team save` não sobrescrevem perfil existente | `tests/integration/test_starter_pack.py::test_agents_load_and_validate`, `tests/integration/test_starter_pack.py::test_pack_declares_no_model`, `tests/integration/test_starter_pack.py::test_starter_profile_references_and_assignments`, `tests/integration/test_starter_pack.py::test_install_never_copies_the_shipped_profile`, `tests/integration/test_builtin_digests.py::test_builtin_digests_match_recorded_vector`, `tests/integration/test_migrate_refresh_doctor.py::test_profile_refresh_dry_run_lists_change`, `tests/integration/test_migrate_refresh_doctor.py::test_profile_refresh_yes_replaces_and_backs_up`, `tests/integration/test_team_cli.py::test_shipped_presets_are_consistent`, `tests/integration/test_team_cli.py::test_team_list_shows_presets_with_starter_marker`, `tests/integration/test_team_cli.py::test_team_list_json`, `tests/integration/test_team_cli.py::test_team_show_development_team`, `tests/integration/test_team_cli.py::test_team_save_copies_active_profile`, `tests/integration/test_team_cli.py::test_team_save_refuses_existing_name`, `tests/integration/test_team_cli.py::test_presets_reference_only_resolvable_catalog_ids`, `tests/integration/test_audit_baseline.py::test_audit_reports_known_and_stays_activatable` |
| 19 | Golden estrutural no CI; LLM sob demanda | `tests/golden/test_golden_structure.py::test_scenario_matches_schema`, `tests/golden/test_golden_structure.py::test_rubric_weights_sum_to_100` |
| 20 | Hash muda com o bit executável | `tests/unit/test_hashing.py::test_executable_bit_changes_digest` |
| 21 | Concorrência não perde atualização | `tests/acceptance/test_acceptance.py::test_criterion_21_concurrent_state_update_is_not_lost` |
| 22 | Linux é o único SO declarado | `tests/acceptance/test_acceptance.py::test_criterion_22_linux_is_the_only_declared_os` |
| 23 | Nenhum script executado automaticamente | `tests/acceptance/test_acceptance.py::test_criterion_23_no_skill_script_is_executed`, `tests/unit/test_scanner.py::test_scripts_are_reported_but_never_executed` |
| 24 | Cobertura dos principais fluxos | CI: gate `pytest --cov=gaara` (`fail_under = 87`, medido ≈ 89%); suíte completa `pytest` |
| 25 | Licença/atribuições/histórico/segredos revisados | `docs/GAARA_MIGRATION.md` §2 (varredura de histórico via `tools/scan_secrets_history.py`), `docs/THIRD_PARTY_NOTICES.md` |

## Golden LLM (sob demanda, fora do CI)
## Golden LLM (sob demanda, fora do CI)

Os cenários em `tests/golden/scenarios/` validam estrutura no CI. A execução com modelo
(N/K por rubrica) é manual — ver `docs/GAARA_MIGRATION.md` §4.2 — por custo e
não-determinismo; nunca no CI padrão.

## Decisões pendentes que não bloqueiam o MVP local

Licença do framework resolvida como **MIT** (Fase 7). Restam para publicação pública:
termos de redistribuição dos advisories NVD e atribuição de baselines DVWA (não
empacotados). Ver `docs/THIRD_PARTY_NOTICES.md`.