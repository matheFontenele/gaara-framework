# GAARA Framework — Plano revisado de arquitetura e implementação

> **Documento de referência para implementação**
> **Versão do plano:** 0.3.0-draft
> **Status:** revisão arquitetural com controles de confiança por projeto, auditoria de agentes e vertical slice antecipado
> **Nome:** GAARA Framework (codinome de trabalho; sujeito a validação)
> **Primeiro host:** OpenCode
> **Core:** Python 3.12+

---

## 0. Resumo das decisões desta revisão

Esta revisão adiciona controles explícitos para conteúdo vindo de repositórios de projeto, amplia o Security Engine para auditar agentes e antecipa um vertical slice real do adaptador OpenCode.

| Tema | Decisão para o MVP |
|---|---|
| Produto | Gerenciador local-first de agentes e skills; não é runtime próprio nem marketplace |
| Host | OpenCode, validado por spike e vertical slice antes de consolidar os contratos |
| Sistema operacional | Linux como único alvo do MVP; Ubuntu 24.04 como referência de desenvolvimento/CI |
| Agentes oficiais iniciais | 5: Orchestrator, Explorer, Implementer, Security e Tester |
| Agentes adicionais | Designer e Git Manager ficam para expansão posterior |
| Skills oficiais iniciais | `gaara-security`, `codebase-research`, `coding-standards`, `verification` e `test-strategy` |
| Skills drop-in | Diretórios globais são descobertos automaticamente; diretórios `.gaara/` de projeto exigem confiança explícita no projeto |
| Agentes locais | Manifesto obrigatório; conteúdo e permissões passam pelo Security Engine antes da ativação |
| Segurança de projeto | Conteúdo em `.gaara/` de repositório é `unknown` por padrão; confiar no projeto autoriza descoberta, não aprovação de componentes |
| Política por projeto | Configuração do projeto pode apenas endurecer a política global; nunca relaxar controles de segurança |
| Security Engine | Audita skills e agentes, incluindo `SKILL.md`, `agent.yaml`, `PROMPT.md`, arquivos auxiliares e permissões solicitadas |
| Ativação drop-in | `skill enable` em item descoberto executa snapshot, scan, resumo e confirmação em um único fluxo |
| Integridade | Snapshot imutável no store; hash inclui conteúdo, caminhos normalizados e bit executável |
| Limites de snapshot | Limites iniciais de arquivos, tamanho total, tamanho por arquivo e profundidade; falhar fechado ao exceder |
| Concorrência | Lock de processo e gravação atômica de estado, perfis e lockfile |
| OpenCode | Spike verifica também isolamento de skills por agente; plano B explícito se o host só oferecer skills globais |
| Vertical slice | Marco 0C entre contratos mínimos e Core completo: uma skill drop-in até artefato OpenCode funcional |
| Golden tests da Gaara | Suíte LLM sob demanda; CI padrão valida apenas estrutura e fixtures determinísticas |
| Site/Registry | Fora do caminho crítico; documentação e vitrine oficial estática podem vir depois |
| Marca | GAARA permanece codinome até validação de marca, domínio e pacote |

**Decisão central:** um repositório clonado não é uma fonte confiável só porque está no disco local. O diretório `.gaara/` de projeto permanece invisível para descoberta até o usuário confiar explicitamente naquele projeto. Mesmo após a confiança, cada agente/skill ainda passa por snapshot, auditoria e aprovação de uso conforme a política.

## 1. Visão do produto

O **GAARA Framework** é um gerenciador modular e independente de host para compor equipes de agentes de IA e associar skills reutilizáveis. Ele administra descoberta, instalação, ativação, associação, auditoria, integridade e geração de configuração para hosts existentes.

O projeto nasce da evolução de uma skill de cibersegurança já existente. Essa skill será preservada como **`gaara-security`**, uma capacidade especializada utilizada pelo agente **Security**. Ela não será misturada ao Orchestrator nem confundida com o mecanismo que audita as extensões instaladas pelo framework.

O usuário poderá:

- Escolher quais agentes oficiais deseja instalar e ativar.
- Adicionar agentes próprios localmente, sem modificar o Core.
- Descobrir skills automaticamente em diretórios drop-in.
- Adicionar skills oficiais, próprias ou de terceiros por diretório local no MVP.
- Associar uma skill a um ou mais agentes.
- Usar perfis globais e por projeto.
- Gerenciar o ambiente por CLI ou editar YAML diretamente.
- Saber quando o conteúdo de uma skill mudou desde a última auditoria.
- Gerar, inspecionar, instalar e remover configurações gerenciadas no OpenCode.

O MVP será **Core confiável + composição local + CLI + Security Engine essencial + adaptador OpenCode**. O marketplace remoto, publicação comunitária, backend, outros hosts e runtime próprio ficam fora do caminho crítico.

### 1.1 Proposta de valor

> Um framework local-first para montar e gerenciar equipes de agentes de IA, combinar skills livremente e integrar a composição escolhida a hosts existentes, com segurança e integridade verificáveis.

### 1.2 Princípios fundamentais

1. **Agentes e skills são entidades independentes.** Podem ser instalados, ativados, versionados e removidos separadamente.
2. **O usuário escolhe sua equipe.** Os agentes oficiais são um starter pack, não uma lista obrigatória ou fechada.
3. **Skills são combináveis.** Uma skill pode atender vários agentes; a atribuição explícita do usuário prevalece sobre recomendações automáticas.
4. **Drop-in para skills locais.** Colocar uma pasta válida no diretório de skills deve ser suficiente para o Core descobri-la.
5. **Manifesto de skill local é opcional.** Sem manifesto, o Core gera metadados mínimos sem modificar o conteúdo de origem.
6. **Agente personalizado é suportado localmente no MVP.** Para agentes, o manifesto será obrigatório porque o Core precisa de papel, prompt e capacidades; fontes remotas ficam para depois.
7. **Core independente de host.** Formatos específicos do OpenCode ficam exclusivamente no adaptador.
8. **Fonte de verdade única.** Perfis e estado desejado são mantidos pelo Core; arquivos do host são artefatos derivados.
9. **Sem sobrescrita silenciosa.** Arquivos pessoais e alterações feitas fora do framework devem ser preservados ou reportados.
10. **Auditar o conteúdo exato que será usado.** O adaptador só pode materializar snapshots cujo hash corresponda ao conteúdo auditado/aprovado.
11. **Projetos clonados não são confiáveis por padrão.** Nada dentro de `.gaara/` de um projeto será descoberto ou carregado antes de `project trust` explícito.
12. **Configuração de projeto só pode endurecer segurança.** Ela pode exigir modo estrito, reduzir limites ou negar capacidades; nunca desativar scanner, afrouxar aprovações ou elevar permissões.
13. **Segurança proporcional à origem, sem confiar cegamente na pasta local.** Skills e agentes locais mostram resumo do scanner e das permissões na primeira ativação.
14. **Scripts não são executados automaticamente.** Importar, descobrir, instalar, auditar ou atualizar não autoriza execução.
15. **Capacidades do host são explícitas.** Não presumir que todos os hosts suportam as mesmas permissões, comandos ou isolamento por agente.
16. **Concorrência e estado são controlados.** Escritas de perfis, estado e lockfile usam lock de processo e substituição atômica.
17. **Evolução incremental.** Validar o OpenCode por spike e vertical slice antes de ampliar o Core.

---

## 2. Escopo

### 2.1 Dentro do MVP

- Spike técnico no OpenCode real antes de fechar os contratos.
- Inventário e preservação da skill de segurança existente.
- Core local-first em Python.
- Manifestos e validação de agentes; manifesto opcional para skills locais.
- Descoberta automática de skills em pastas drop-in globais; descoberta de conteúdo em `.gaara/` de projeto somente após confiança explícita no projeto.
- Importação/snapshot de skills e agentes para store gerenciado e imutável.
- Hash SHA-256 determinístico que inclui bit executável e metadados canônicos do arquivo.
- Limites de snapshot e rejeição de symlinks.
- Perfis globais e por projeto, com política de projeto apenas restritiva.
- Associações skills ↔ agentes, tags oficiais controladas e tags locais livres.
- CLI com ativação drop-in simplificada, confiança/revogação de projeto, auditoria, dry-run e doctor.
- Security Engine que audita skills e agentes, incluindo manifestos, prompts e permissões solicitadas.
- Escrita atômica e locks para proteger estado, perfis e lockfile contra CLI concorrentes.
- Cinco agentes oficiais iniciais e skills com consumidores definidos.
- Adaptador OpenCode com dry-run, instalação gerenciada, uninstall seguro e doctor/drift.
- Testes unitários, integração, golden tests de migração da skill de segurança e teste de contrato para versão fixa do OpenCode.
- Documentação técnica e exemplos locais.

### 2.2 Fora do MVP

- Registry remoto e marketplace comunitário.
- Votos, comentários, avaliações, perfis de autores ou moderação.
- Instalação de agentes/skills remotos por ID em um catálogo público.
- Backend, banco de dados ou serviço de contas.
- Website completo de marketplace. Um site estático de documentação/vitrine oficial pode vir depois do Core.
- Adaptadores Claude Code, Codex e outros hosts.
- Runtime próprio de execução de agentes.
- Atualização remota automatizada, rollback avançado e resolução automática de conflitos de overrides.
- Sandbox universal para execução de scripts. O framework deve declarar limites do host e nunca prometer isolamento que não controla.
- Suporte oficial a macOS e Windows no MVP; o alvo inicial é Linux.
- Tradutor PT→EN obrigatório. A hipótese só será avaliada por experimento separado.

### 2.3 Pós-MVP planejado

- Agentes oficiais Designer e Git Manager.
- Skills UI/UX Design, Accessibility, Design System e Git Safe.
- Overrides e forks locais com reconciliação de atualização.
- Atualização via Git/Registry, diff avançado e rollback.
- Catálogo/Registry estático oficial e, se houver demanda, fontes comunitárias.
- Site de documentação e vitrine dos pacotes oficiais.
- Adaptadores adicionais.
- Runtime próprio, somente com justificativa concreta.

---

## 3. Modelo conceitual

### 3.1 Agente

Um agente é um papel especializado, composto por instruções, capacidades, ferramentas, preferências de modelo e metadados de delegação.

No MVP:

- Agentes oficiais são incluídos no pacote do projeto.
- O usuário pode adicionar agentes próprios a partir de um diretório local.
- Agentes locais personalizados exigem `agent.yaml` e um arquivo de instruções (por exemplo, `PROMPT.md`).
- Não haverá download de agentes de marketplace/Registry remoto.
- Agentes podem ser instalados e ativados independentemente.

O manifesto de agente é obrigatório no MVP. Isso mantém a descoberta e a validação simples e evita inferências ambíguas de papel, ferramentas e compatibilidade.

### 3.2 Skill

Uma skill é uma capacidade reutilizável, normalmente composta por `SKILL.md` e, opcionalmente, referências, assets e scripts.

No MVP:

- Skills locais podem ser descobertas automaticamente por drop-in.
- Manifesto complementar é opcional para skills locais.
- Se não houver manifesto, o Core gera um registro local com ID, nome inferido, origem, caminho, hash e metadados de auditoria.
- O Core não altera o `SKILL.md` ou os arquivos de origem para inserir metadados.
- O padrão de conteúdo permanece compatível com o formato `SKILL.md` usado pelos hosts.

Diretórios de descoberta propostos:

- Global: `${XDG_CONFIG_HOME:-~/.config}/gaara/skills/`.
- Por projeto: `.gaara/skills/` na raiz do projeto, **somente depois de confiança explícita no projeto**.
- Agentes personalizados globais: `${XDG_CONFIG_HOME:-~/.config}/gaara/agents/`.
- Agentes personalizados por projeto: `.gaara/agents/`, **somente depois de confiança explícita no projeto**.

O nome `gaara` nesses caminhos é provisório e poderá ser alterado após validação da marca. No MVP, caminhos e permissões serão definidos para Linux; não prometer compatibilidade com outros sistemas operacionais.

### 3.3 Origem e proveniência

O Core distingue origem técnica e proveniência percebida:

- `builtin`: incluído e mantido pelo projeto.
- `local`: encontrado/importado de diretório local.
- `git`: futuramente obtido diretamente de repositório Git.

Para itens `local`, registrar também a proveniência quando for possível inferi-la:

- `user_authored`: declarado pelo usuário, sem evidência contrária.
- `unknown`: proveniência não confirmada.
- `git_checkout`: existe `.git` com remoto configurado; conteúdo local pode ter vindo de fonte externa.

A presença de `.git` não prova que o conteúdo é malicioso, mas impede classificá-lo automaticamente como autoria local confiável. O diretório `.git` não será copiado para o snapshot nem incluído no hash do pacote. Os dados mínimos de remoto podem ser registrados como metadado de proveniência, sem credenciais.

### 3.3.1 Confiança explícita no projeto

Um repositório pode conter `.gaara/` com instruções, agentes, skills ou configurações preparadas por terceiros. Por isso:

- A presença de `.gaara/` pode ser detectada por metadados do diretório, mas seu conteúdo não será enumerado, parseado, descoberto nem carregado automaticamente.
- O diretório `.gaara/` deve ser um diretório real dentro da raiz do projeto; se ele próprio for symlink ou resolver para fora da raiz, rejeitar e reportar.
- O usuário deverá executar `gaara project trust <caminho>` e confirmar que reconhece a origem daquele projeto.
- A confiança autoriza apenas a leitura da configuração e a descoberta de candidatos. **Não aprova agentes/skills, não ignora o scanner e não autoriza scripts.**
- Componentes encontrados continuam com proveniência `unknown` e passam pelo fluxo normal de snapshot, auditoria, resumo de permissões e aprovação.
- A confiança do projeto é registrada fora do repositório, no estado global do usuário, vinculada ao caminho canônico e a uma impressão de identidade do projeto. Mudança material de identidade exige nova confirmação.
- `gaara project untrust <caminho>` revoga a confiança. Após a revogação, o Core deixa de ler `.gaara/` daquele projeto e não o utiliza em novas gerações.
- A configuração do projeto pode somente endurecer a política global: ativar `strict`, reduzir limites, negar ferramentas ou exigir revisões adicionais. Não pode desativar verificações, reduzir severidades, aprovar conteúdo, ampliar permissões ou substituir políticas globais mais restritivas.

O comando de confiança não deve ser acionado automaticamente por scripts de instalação, hooks do repositório ou instruções contidas no próprio projeto.

### 3.4 Relação entre agentes e skills

- Um agente pode ter zero ou várias skills associadas.
- Uma skill pode ser atribuída a vários agentes.
- Skills instaladas não são automaticamente ativadas.
- Skills recomendadas não são dependências obrigatórias.
- Atribuição explícita do usuário tem prioridade sobre recomendação por tags.
- O Core deve verificar se a skill está habilitada e aprovada antes de disponibilizá-la ao agente.
- A remoção deve avisar sobre referências e permitir desassociação explícita.

#### Tags de compatibilidade

As tags oficiais usarão um vocabulário controlado pequeno e documentado. Lista inicial proposta:

- `orchestration`
- `research`, `codebase`
- `implementation`, `coding`
- `security`, `appsec`, `threat-modeling`
- `testing`, `verification`, `quality`
- `ui-ux`, `accessibility`, `design-system`
- `git`, `version-control`
- `documentation`, `automation`, `devops`
- `frontend`, `backend`, `api`, `database`, `data-engineering`

Mantenedores só podem publicar agentes/skills oficiais com tags desse vocabulário ou propor alteração versionada da taxonomia. Componentes locais podem usar tags livres; recomenda-se namespace `user:<slug>` para evitar colisões. Tags livres não são convertidas automaticamente em tags oficiais. A recomendação de skills compara tags canônicas iguais e apresenta a correspondência como sugestão, não como garantia de compatibilidade.

### 3.5 Perfis

Um perfil representa uma composição de agentes, skills e associações para um contexto de trabalho.

Perfis funcionais no MVP:

- `default`: Orchestrator, Explorer, Implementer, Security e Tester, com skills iniciais correspondentes.
- `implementation`: Explorer, Implementer e Tester; Orchestrator pode ser ativado conforme preferência.
- `security-review`: Explorer e Security, com `gaara-security`; Orchestrator pode coordenar se estiver habilitado.

Perfis `frontend` com Designer e perfis que usam Git Manager serão exemplos de expansão futura, não devem aparecer como perfis prontos funcionais antes da inclusão desses agentes.

O usuário poderá criar perfis próprios. Cada perfil deve referenciar somente componentes instalados e declarar componentes ausentes como erro/aviso de validação, nunca como se estivessem disponíveis.

### 3.6 Host

O host é o ambiente que executa agentes e disponibiliza ferramentas. O MVP suporta somente OpenCode, após validação de versão e contrato.

A arquitetura deve permitir adaptadores futuros, mas não anunciar compatibilidade com Claude Code ou Codex até que exista adaptador e teste reais.

---

## 4. Equipe inicial de agentes e skills

### 4.1 Starter pack do MVP

O MVP terá **cinco agentes oficiais**, para que a skill de segurança original tenha um consumidor real e as skills iniciais estejam ligadas a especialistas.

| Agente | Papel | Skills iniciais associadas |
|---|---|---|
| Orchestrator | Coordenação e delegação | Nenhuma obrigatória; usa contexto mínimo |
| Explorer | Pesquisa e investigação do código | `codebase-research` |
| Implementer | Implementação de código | `coding-standards` |
| Security | Segurança de aplicações | `gaara-security` |
| Tester | Testes e qualidade | `verification`, `test-strategy` |

O agente Orchestrator poderá receber uma skill de coordenação no futuro, mas não será criada uma skill artificial apenas para preencher a associação.

### 4.2 Orchestrator

**Objetivo:** receber solicitações, avaliar escopo, dividir tarefas, selecionar especialistas e consolidar resultados.

Responsabilidades:

- Criar plano quando a tarefa exigir múltiplas etapas.
- Delegar somente para agentes instalados e habilitados no perfil.
- Passar contexto e skills estritamente necessários.
- Acompanhar dependências, evidências, falhas e bloqueios.
- Solicitar nova implementação ou revisão quando necessário.
- Consolidar resultados, arquivos alterados e testes executados.

Limites:

- Não assumir automaticamente o trabalho de todos os especialistas.
- Não delegar para agentes ausentes/desativados.
- Não aprovar operações destrutivas ou sensíveis em nome do usuário.
- Não carregar indiscriminadamente todas as skills em cada tarefa.

### 4.3 Explorer

**Objetivo:** entender o repositório e localizar os pontos relevantes para uma mudança.

Responsabilidades: explorar diretórios, linguagens, dependências, padrões, fluxos, chamadas, componentes e testes; procurar implementações semelhantes; entregar caminhos e evidências.

Limites: preferencialmente somente leitura; não implementar como função normal; não concluir sem evidência no código.

### 4.4 Implementer

**Objetivo:** transformar requisitos e decisões em alterações funcionais de código.

Responsabilidades: implementar funcionalidades e correções, lógica de negócio, APIs, integrações e persistência; integrar componentes; seguir convenções do repositório; manter escopo e relatar alterações.

Limites: não alterar arquivos alheios ao escopo; respeitar decisões visuais quando Designer for adicionado; encaminhar trabalho visual especializado ao Designer futuro.

### 4.5 Security

**Objetivo:** revisar aplicações e repositórios sob perspectiva de segurança.

Responsabilidades: analisar autenticação, autorização, sessões, segredos, entrada não confiável, arquivos, uploads, chamadas externas e execução de comandos; identificar caminhos de exploração plausíveis; distinguir vulnerabilidades concretas de hardening opcional; apresentar evidências e recomendações.

O agente Security utiliza a skill `gaara-security` quando ela estiver instalada, habilitada e aprovada. O Security Agent não é o Security Engine do framework.

Limites: preferencialmente somente leitura; não realizar pentest em sistemas reais sem autorização e escopo; não prometer segurança absoluta; correções ficam normalmente com Implementer.

### 4.6 Tester

**Objetivo:** validar comportamento e produzir evidências de qualidade.

Responsabilidades: identificar estratégia de testes, criar/ajustar testes quando delegado, executar validações, identificar regressões e informar comandos, resultados e falhas.

Limites: não declarar aprovação se testes não foram executados; distinguir passed, failed, skipped, blocked e not_run; correções ficam normalmente com Implementer.

### 4.7 Expansão posterior de agentes

Estes agentes continuam no desenho do produto, mas não fazem parte do starter pack do MVP:

- **Designer:** especialista em design visual, UI/UX, identidade visual, layout, responsividade, acessibilidade e estilização de interfaces. Não é arquiteto de software.
- **Git Manager:** especialista em estado do repositório, branches, diffs, commits, tags, changelog e versionamento. Operações destrutivas, push e release respeitam confirmação/política explícita.

Quando esses agentes forem introduzidos, suas skills consumidoras também serão adicionadas:

- Designer: `ui-ux-design`, `accessibility`, `design-system`.
- Git Manager: `git-safe`, `conventional-commits`.

Novos agentes podem ser adicionados sem alterar o Core, desde que respeitem o contrato de agente.

### 4.8 Regras de delegação

O Orchestrator chama o mínimo de agentes necessário. Exemplos:

- Pesquisa de código: Explorer.
- Implementação simples: Explorer quando necessário, Implementer e Tester quando pertinente.
- Revisão de segurança: Explorer e Security.
- Mudança com impacto de segurança: Explorer, Security, Implementer para correção e Tester para validação.
- Fluxo com interface visual: Designer será chamado quando estiver instalado; Implementer integra a solução.
- Versionamento: Git Manager quando instalado; no MVP, o usuário pode continuar usando Git diretamente, sem agente oficial dedicado.

Os fluxos são orientativos, não uma sequência rígida.

---

## 5. Descoberta local e instalação de componentes

### 5.1 Skills drop-in

O usuário pode copiar uma pasta contendo `SKILL.md` para:

- `~/.config/gaara/skills/<nome>/` para descoberta global.
- `.gaara/skills/<nome>/` para descoberta no projeto.

O Core descobre automaticamente novas pastas válidas. Descoberta não significa ativação: o componente aparece na listagem como `discovered` até ser importado/snapshotado, auditado e habilitado.

Se não houver manifesto:

- Gerar ID local namespaced, por exemplo `local/<slug>`; resolver colisões com erro e sugestão, sem sobrescrever.
- Inferir nome e descrição do frontmatter/título quando possível.
- Registrar origem, caminho, proveniência, hash e estado de auditoria no banco de estado/registro local (arquivos, não DB no MVP).
- Não escrever arquivos auxiliares dentro da pasta de origem.

### 5.2 Agentes locais

Agentes próprios são suportados no MVP por diretório local, com estrutura mínima documentada:

```text
meu-agente/
├── agent.yaml
└── PROMPT.md
```

O manifesto é obrigatório para declarar ID, nome, descrição, versão local, ferramentas/capacidades e tags aceitas de skills. Não haverá download de agentes comunitários/Registry remoto no MVP.

### 5.3 Importação e snapshot

O Core deve copiar o conteúdo descoberto para um **store gerenciado por conteúdo**, por exemplo:

`~/.local/share/gaara/store/sha256/<digest>/`

Fluxo:

1. Descobrir a pasta de origem.
2. Validar caminhos, arquivos e symlinks.
3. Excluir metadados VCS (`.git`) do snapshot e do hash; coletar apenas indício de remoto para proveniência, sem copiar credenciais.
4. Construir snapshot determinístico.
5. Aplicar limites iniciais: até 500 arquivos por componente, 25 MiB de conteúdo total, 5 MiB por arquivo e profundidade máxima de 12 diretórios. Se qualquer limite for excedido, interromper a importação com erro claro; não truncar silenciosamente. Os valores poderão ser reduzidos por política global e ajustados após o inventário da Gaara.
6. Calcular SHA-256 sobre registros canônicos de arquivos em ordem estável, incluindo caminho relativo normalizado, tipo, tamanho, bit executável e bytes brutos do conteúdo. O bit executável POSIX (`is_executable`) **faz parte do hash**, pois altera a natureza de scripts/arquivos. Não incluir mtime, uid, gid ou proprietário.
7. Copiar para store de forma atômica.
8. Auditar o snapshot armazenado.
9. Usar exclusivamente esse snapshot aprovado na geração do host.

O adaptador nunca deve ler a pasta drop-in viva depois da auditoria. Isso elimina a condição TOCTOU entre auditoria e instalação. Se a origem mudar, o Core detecta o novo hash e exige `refresh`, novo snapshot e nova auditoria.

### 5.4 Symlinks e caminhos

No MVP, **symlinks são rejeitados** durante a importação de skills e agentes. A regra evita links para fora do pacote, conteúdo não coberto pelo hash e diferenças entre plataformas.

Também rejeitar:

- Path traversal (`../`) após normalização.
- Caminhos absolutos dentro do pacote.
- Arquivos especiais e sockets.
- Hardlinks no MVP (arquivos regulares devem ter `st_nlink == 1`).
- Arquivos que escapem da raiz do pacote após resolução.

Uma futura versão poderá suportar symlinks internos com validação estrita, mas isso não é requisito do MVP.

---

### 5.5 Limites, arquivos e hash canônico

Os limites de snapshot são defaults do MVP e devem ser configuráveis apenas por política global confiável, respeitando limites máximos fixos no Core. Configuração de projeto pode reduzir esses limites, nunca aumentá-los. Arquivos ignorados devem ser documentados (no mínimo `.git/` e metadados de VCS); não ignorar diretórios arbitrários sem regra explícita.

O hash é calculado por registros com framing não ambíguo, ordenação lexicográfica UTF-8 dos caminhos relativos normalizados e bytes brutos do arquivo. O registro inclui `path`, `file_type`, `size`, `is_executable` e conteúdo. O modo executável entra como booleano derivado dos bits POSIX de execução; outros metadados de permissões, timestamps e proprietário não entram no hash. O formato canônico e vetores de teste serão documentados no `SPEC.md`.

## 6. Configuração, perfis e atribuições

### 6.1 Fonte de verdade

O Core mantém o estado desejado em YAML. O adaptador gera arquivos derivados para o host. Alterar arquivos gerados diretamente no host não altera automaticamente o estado do GAARA; o `doctor` detecta drift e orienta a reconciliação.

### 6.2 Locais propostos

Global:

- Configuração: `~/.config/gaara/` (respeitar XDG).
- Store: `~/.local/share/gaara/` (respeitar XDG).

Projeto:

- Configuração e drop-ins: `.gaara/`, mas só podem ser lidos depois de `gaara project trust <caminho>`.
- Skills drop-in: `.gaara/skills/`.
- Agentes locais: `.gaara/agents/`.
- Estado de confiança do projeto: sempre armazenado fora do repositório, no diretório global do usuário.

A precedência de valores não relacionados à segurança será determinística e testada: defaults do pacote → perfil global → configuração de projeto confiada → overrides explícitos. Para segurança, aplicar uma combinação monotônica: a configuração do projeto pode restringir mais, nunca relaxar a política global. Se houver conflito, vence a regra mais restritiva. Uma configuração de projeto não pode alterar o registro de confiança, aprovar pacotes ou desabilitar scanner/avisos.

### 6.3 Exemplo coerente de `profiles/default.yaml`

O exemplo abaixo usa somente os cinco agentes e as cinco skills do starter pack. Nenhuma skill está habilitada sem um consumidor/atribuição coerente.

```yaml
schema_version: 1
profile:
  name: default

agents:
  builtin/orchestrator:
    enabled: true
  builtin/explorer:
    enabled: true
  builtin/implementer:
    enabled: true
  builtin/security:
    enabled: true
  builtin/tester:
    enabled: true

skills:
  builtin/gaara-security:
    enabled: true
  builtin/codebase-research:
    enabled: true
  builtin/coding-standards:
    enabled: true
  builtin/verification:
    enabled: true
  builtin/test-strategy:
    enabled: true

assignments:
  builtin/explorer:
    skills:
      - builtin/codebase-research
  builtin/implementer:
    skills:
      - builtin/coding-standards
  builtin/security:
    skills:
      - builtin/gaara-security
  builtin/tester:
    skills:
      - builtin/verification
      - builtin/test-strategy
```

### 6.4 Lockfile

Manter `gaara.lock` (nome provisório) para registrar:

- ID e tipo de cada componente.
- Versão ou identificador local.
- Origem e proveniência.
- Hash SHA-256 do snapshot.
- Dependências resolvidas.
- Estado/versão da auditoria associada ao hash.
- Adaptador/versão de host usados na última geração, quando relevante.

O lockfile permite reproduzir a composição e identificar mudanças. O formato (JSON ou YAML) será definido no spike/contrato; deve ser canônico e determinístico.

Todas as gravações do lockfile, estado de descoberta/auditoria, perfis e confiança de projeto devem usar lock de processo e escrita atômica. No Linux, usar `fcntl.flock` (ou mecanismo equivalente comprovado), gravar arquivo temporário no mesmo filesystem, executar `fsync` no arquivo, substituir com `os.replace` e sincronizar o diretório pai. Operações concorrentes devem aguardar com timeout ou falhar com mensagem clara; nunca produzir lockfile parcialmente escrito. Definir ordem única de aquisição quando mais de um lock for necessário para evitar deadlocks.

### 6.5 Overrides e customização

No MVP, o usuário pode criar agente próprio local e skill própria drop-in. Um mecanismo completo de override/fork de pacote oficial será pós-MVP.

Não editar diretamente pacotes oficiais no store. Qualquer alteração deve criar novo snapshot local e novo hash, invalidando auditoria/aprovação anterior.

---

## 7. CLI

A CLI é a interface principal de gerenciamento. Sintaxe abaixo é proposta e deve ser padronizada na implementação.

```bash
# Inicialização e diagnóstico
gaara init
gaara list
gaara doctor
gaara doctor --context

# Confiança de projetos
gaara project trust .
gaara project untrust /caminho/do/projeto
gaara project status

# Agentes
gaara agent list
gaara agent add ./meu-agente
gaara agent enable local/meu-agente
gaara agent disable builtin/security
gaara agent remove local/meu-agente

# Skills
gaara skill list
gaara skill list --agent builtin/explorer
gaara skill add ./skill-fora-do-drop-in
gaara skill refresh local/minha-skill
gaara skill enable local/minha-skill
gaara skill disable builtin/gaara-security
gaara skill assign local/minha-skill builtin/explorer
gaara skill unassign local/minha-skill builtin/explorer
gaara skill remove local/minha-skill

# Segurança
gaara audit local/minha-skill
gaara audit local/meu-agente
gaara audit --all

# Perfis
gaara profile list
gaara profile create implementation
gaara profile use implementation

# OpenCode
gaara install --host opencode --dry-run
gaara install --host opencode
gaara uninstall --host opencode
gaara doctor --host opencode

gaara validate
```

### 7.1 Semântica

- `add <path>`: importa/snapshota um componente a partir de caminho explícito, inclusive quando estiver fora dos diretórios drop-in. Não implica ativação. Para conteúdo já encontrado em drop-in, não é necessário executar `add`.
- `enable <id>` em componente já instalado: verifica dependências, hash e estado atual de auditoria/aprovação antes de ativar.
- **`skill enable <id>` em skill `discovered`:** executa, em um único fluxo, snapshot para o store, hash, scan aplicável, apresentação do resumo de achados/permissões e confirmação do usuário. Se o usuário recusar, a skill permanece snapshotada/auditada, mas desativada. Se houver achado bloqueante, não ativa.
- **`agent enable <id>` em agente local descoberto/importado:** aplica fluxo equivalente, incluindo auditoria de `agent.yaml`, `PROMPT.md`, arquivos relacionados e resumo de ferramentas/permissões.
- `disable`: desativa sem apagar o pacote.
- `assign`: associa skill a agente; não instala nem habilita automaticamente uma skill bloqueada ou inativa.
- `refresh`: compara pasta de origem com snapshot, cria novo snapshot e executa nova auditoria quando o hash mudar.
- `remove`: remove do estado gerenciado após verificar referências; não apaga origens externas ou arquivos pessoais sem opção explícita.
- `audit`: analisa somente snapshot, nunca executa scripts.
- `project trust`: autoriza leitura e descoberta do `.gaara/` daquele projeto, mas não aprova componentes nem relaxa segurança.
- `project untrust`: revoga a autorização de leitura do `.gaara/` do projeto.
- `install --dry-run`: apresenta exatamente quais arquivos gerenciados seriam criados, alterados ou removidos, sem escrever.
- `install`: gera/aplica configuração de host de modo seguro e idempotente.
- `uninstall --host`: remove apenas artefatos gerenciados e inalterados.
- `doctor`: valida estado, confiança do projeto, referências, hashes, capacidades do host, drift, concorrência e custos aproximados de contexto.

### 7.2 Atalhos OpenCode

Comandos slash ou plugin próprio podem ser considerados depois. No MVP, CLI é a fonte de operações determinísticas. Não depender de um prompt de LLM para editar arquivos de configuração, instalar ou remover pacotes.

## 8. Security Engine

O Security Engine protege o ecossistema GAARA. Ele é diferente do agente Security, que revisa aplicações dos usuários. O Engine audita **skills e agentes**, porque um agente define ferramentas, permissões e instruções que podem induzir o host a executar ações de alto impacto.

### 8.1 Política por origem

**Componentes `builtin`:** conteúdo empacotado pelo projeto, versionado e coberto por testes. O hash é verificado antes de uso; mudanças não previstas no pacote são bloqueadas.

**Componentes `local` globais:** fluxo de menor atrito, mas sem confiança automática. Skills e agentes recebem snapshot e scan obrigatório. Na primeira ativação, a CLI exibe resumo de achados e permissões solicitadas; o usuário confirma. `strict` exige política mais restritiva.

**Componentes em `.gaara/` de projeto:** proveniência `unknown` por padrão. Antes de descoberta ou leitura da configuração, o usuário precisa confiar explicitamente no projeto. Essa confiança não aprova componentes. Após descoberta, cada agente/skill ainda passa por snapshot, scan, resumo e confirmação de ativação. Um `.git` com remote é mais um indício de proveniência externa, não motivo para confiar no conteúdo.

**Componentes externos/Git:** fora do MVP como fluxo de distribuição remoto; quando adicionados, deverão seguir auditoria completa, hash, proveniência e aprovação explícita.

### 8.2 Escopo de auditoria de skills e agentes

Para skills, analisar:

- `SKILL.md`, manifesto opcional, referências, assets textuais e scripts incluídos.
- Instruções de prompt injection, pedidos para ignorar políticas ou expor contexto/segredos.
- Comandos shell, download/execução, acesso a arquivos, rede e dados sensíveis.
- Scripts presentes, interpretadores e bits executáveis.

Para agentes, analisar:

- `agent.yaml` e todos os manifestos referenciados.
- `PROMPT.md` e arquivos auxiliares de instruções.
- Pedidos de ferramentas amplas, como `bash`, escrita/edição irrestrita, rede, MCPs e acesso abrangente a arquivos.
- Instruções para contornar confirmações, políticas do host ou limites definidos pelo usuário.
- Divergências entre capacidades declaradas e permissões necessárias para o papel.

A primeira ativação de um agente deve exibir resumo de ferramentas, permissões, capacidades não suportadas pelo host e achados do scanner. Agentes `builtin` podem usar evidência de build/teste e hash do pacote oficial, mas também devem passar por verificação de integridade.

### 8.3 Regras mínimas do scanner

- Caracteres Unicode invisíveis e controles suspeitos.
- Instruções de prompt injection e tentativas de contornar políticas.
- Comandos destrutivos ou de alto risco.
- Padrões de download encadeado com execução (`curl | sh`, equivalentes).
- Scripts presentes e linguagens/interpretadores associados.
- Referências a variáveis de ambiente, tokens, chaves e arquivos sensíveis.
- Indícios de transmissão externa de dados.
- Escrita, exclusão ou alteração de arquivos fora do escopo declarado.
- Permissões excessivas ou sem justificativa.
- Conteúdo ofuscado ou codificado de forma suspeita.
- Solicitações amplas de ferramentas no manifesto de agente ou no prompt.

O MVP faz análise estática; não executa scripts nem avalia dinamicamente comportamento.

### 8.4 Resultado, aprovação e atualização do scanner

Estados possíveis incluem `discovered`, `snapshotted`, `not_audited`, `audited_no_findings`, `audited_with_findings`, `approval_required`, `approved_by_user`, `approval_carried_forward`, `blocked` e `modified_since_audit`.

O relatório apresenta hash, origem, proveniência, arquivos analisados, achados, severidade, confiança, arquivo/linha, evidência, permissões e limitações.

A decisão do usuário é associada ao hash do conteúdo, conjunto de permissões e achados conhecidos. A versão do scanner e das regras também fica registrada para rastreabilidade, mas uma simples atualização do scanner **não deve exigir aprovação manual de todos os componentes novamente**:

1. O Core reescaneia automaticamente o snapshot usando a nova versão do scanner/regras.
2. Compara achados normalizados, severidade e permissões com a última decisão registrada.
3. Se não houver achados novos, aumento de severidade ou ampliação de permissões/capacidades, mantém a decisão anterior e registra `approval_carried_forward` com a nova auditoria.
4. Se surgir achado novo, achado mais grave ou permissão/capacidade mais ampla, altera o estado para `approval_required` e solicita nova decisão.
5. Se o conteúdo/hash mudar, a aprovação anterior não se aplica: exige novo snapshot, scan e decisão.

O modo `strict` pode exigir decisão explícita mais conservadora, mas essa política deve ser visível ao usuário e não ser acionada silenciosamente por configuração de projeto.

### 8.5 Snapshot aprovado e proteção TOCTOU

O adaptador recebe exclusivamente o snapshot no store cujo hash foi auditado e aprovado. Ele não pode ler a pasta drop-in original no momento de gerar configuração.

No `install --host`, o Core revalida o hash do snapshot no store antes da materialização. Se houver divergência, interrompe a instalação e retorna `modified_since_audit`.

### 8.6 Symlinks, arquivos especiais e path traversal

O MVP rejeita symlinks e arquivos especiais. Caminhos são normalizados e validados antes de leitura/cópia. Nenhum arquivo pode escapar da raiz do pacote. `.git` é excluído do snapshot; metadados de remoto podem ser registrados sem credenciais.

### 8.7 Limitações explícitas

- Análise estática não prova segurança.
- Instruções podem ser maliciosas mesmo sem scripts.
- Permissões declaradas não equivalem a sandbox.
- O host pode não aplicar permissões granulares.
- O GAARA deve reportar limitações reais do OpenCode, não prometer isolamento inexistente.
- Scripts de terceiros nunca são executados automaticamente.

## 9. OpenCode Adapter

Este é o maior risco de integração do MVP. Por isso, o adaptador será precedido por um spike no OpenCode instalado e por um teste de contrato com versão fixa.

### 9.1 Spike técnico obrigatório

Antes de fechar o contrato do adaptador:

1. Identificar a versão exata do OpenCode usada no ambiente de desenvolvimento.
2. Consultar a documentação correspondente a essa versão.
3. Criar manualmente um agente simples e uma skill simples no formato suportado.
4. Validar descoberta, ativação e execução real.
5. Identificar caminhos de configuração global e por projeto.
6. Verificar como o host representa ferramentas, permissões, modelo e skills.
7. Determinar quais capacidades não são suportadas ou só podem ser aproximadas.
8. **Testar explicitamente se skills podem ser limitadas/isoladas por agente.** Verificar se a descoberta global do host torna toda skill acessível a todos os agentes ou se há mecanismo nativo de escopo por agente.
9. Registrar evidências e arquivos de exemplo no documento do spike.

Não assumir nomes de campos, caminhos ou capacidades a partir de versões antigas, exemplos de terceiros ou memória.

#### Resultado obrigatório sobre escopo de skills por agente

O spike deve classificar o suporte do OpenCode em uma destas categorias:

- `native_per_agent`: o host aplica escopo real de skill por agente.
- `prompt_referenced`: não há isolamento nativo, mas o adaptador consegue incluir referências/conteúdo de skills selecionadas nas instruções daquele agente.
- `global_only`: o host descobre skills globalmente; atribuição no GAARA é organizacional/recomendatória, não controle de acesso.
- `unsupported`: não há mecanismo confiável para representar a associação.

**Plano B:** se o host só oferecer skills globais, o adaptador pode referenciar explicitamente as skills atribuídas no prompt do agente, quando tecnicamente viável, e deve informar que isso não impede o agente de acessar outras skills globalmente descobertas. `assign` no Core não será apresentado como sandbox nem isolamento de permissão. `doctor` e `install` devem exibir essa limitação. O usuário poderá optar por não publicar skills globais que não deseja disponibilizar no host.

### 9.1.1 Vertical slice antecipado (marco 0C)

Antes da implementação completa do Core, construir uma prova de ponta a ponta com o mínimo de código possível:

1. Colocar uma skill simples com `SKILL.md` no diretório drop-in global do usuário.
2. Descobrir a skill e apresentar seu ID/estado.
3. Executar `skill enable <id>` e realizar snapshot no store.
4. Calcular hash determinístico e verificar limites/symlinks.
5. Executar um scan mínimo (não é o Security Engine completo).
6. Apresentar resumo e solicitar confirmação.
7. Gerar um artefato OpenCode a partir do snapshot aprovado.
8. Validar manualmente e/ou por teste de contrato que o OpenCode descobre e utiliza o artefato.

Este marco não implementa perfis completos, Registry, scanner completo ou suporte a todos os agentes. Seu objetivo é validar cedo os formatos, caminhos, escopo de skills por agente e o caminho real do host. O resultado deve atualizar o `SPEC.md` e a matriz de capacidades antes de ampliar o Core.

Critério de conclusão: fluxo reproduzível `drop-in → discovered → snapshot → hash → scan → confirmação → artefato OpenCode`, usando somente o snapshot aprovado.

### 9.2 Geração gerenciada

O adaptador deverá:

- Traduzir somente agentes/skills habilitados no perfil ativo.
- Copiar/gerar arquivos a partir dos snapshots auditados no store.
- Fazer backup antes de alterar arquivos existentes.
- Ser idempotente: repetição não duplica entradas.
- Evitar substituir configurações globais ou arquivos pessoais sem consentimento.
- Informar capacidades suportadas, aproximadas e não suportadas.

### 9.3 Marcadores e inventário de propriedade

Cada artefato gerado deve ser identificável como gerenciado. Usar, conforme o formato real do host:

- marcador/comentário no próprio arquivo quando suportado; e/ou
- arquivo lateral de inventário gerenciado pelo GAARA, contendo caminho, tipo, hash do conteúdo gerado, perfil, versão do adaptador e data de geração.

O inventário não deve ser a única proteção: no `uninstall`, recalcular o hash do arquivo existente e comparar com o hash registrado.

### 9.4 `uninstall` seguro

- Remover somente arquivos criados pelo GAARA e ainda idênticos ao hash gerado.
- Se o usuário editou o arquivo, não apagar: marcar como drift e solicitar decisão.
- Não apagar diretórios compartilhados nem configuração do host inteira.
- Preservar backups e apresentar relatório do que foi removido/preservado.

### 9.5 Dry-run e drift

`install --dry-run` deve mostrar operações planejadas sem modificar arquivos.

`doctor --host opencode` deve detectar:

- Arquivo gerenciado removido.
- Arquivo gerenciado editado manualmente.
- Configuração ativa no host que não corresponde ao perfil.
- Agente/skill gerado cujo hash não corresponde ao inventário.
- Componente removido do perfil mas ainda presente no host.
- Capacidades solicitadas que o host não consegue aplicar.

### 9.6 Matriz de compatibilidade e CI

A Fase 0 deve selecionar e registrar uma versão exata do OpenCode para o MVP. O projeto manterá:

- versão mínima suportada;
- versão fixada no teste de contrato/CI;
- versão testada localmente;
- limitações conhecidas.

O CI executará um teste de contrato contra a versão fixada, validando geração, localização, schema/estrutura e comportamento básico dos artefatos. Não declarar compatibilidade com outras versões até testá-las.

---

## 10. Migração da Gaara Security existente

A skill atual é um ativo do projeto. A migração não pode ser tratada como simples renomeação ou cópia de diretório.

### 10.1 Inventário antes de alterar

O agente implementador deve inspecionar o repositório original e registrar:

- Instruções (`SKILL.md`) e estrutura de diretórios.
- Referências, assets e scripts.
- Adaptadores ou convenções específicas do host atual.
- Funcionalidades e fluxos de segurança já existentes.
- Dependências e ferramentas esperadas.
- Licenças e atribuições de conteúdo próprio/terceiros.
- Histórico do Git, origem pública/privada e possíveis segredos.

Não mover, excluir ou reescrever o repositório de origem antes de inventariar e confirmar o plano de migração.

### 10.2 Golden tests de preservação

Criar cenários representativos do comportamento atual antes da migração. Cada cenário deve conter contexto de entrada, objetivo de análise, categorias de achados esperadas, evidências mínimas, severidade, limites comportamentais e rubrica de avaliação.

Separar duas suítes:

- **CI determinístico:** valida estrutura dos cenários, presença de entradas/saídas esperadas, fixtures, schemas e rubricas. Não chama LLM.
- **Golden LLM sob demanda:** executa os cenários contra o modelo/host escolhido, repetindo cada cenário K vezes e avaliando por rubrica. O relatório registra taxa de aprovação N/K, falhas críticas, modelo, versão, parâmetros e data. N, K e limiares devem ser definidos depois do inventário da skill, sem exigir igualdade literal de respostas.

A suíte LLM não roda no CI padrão por custo e não determinismo. Executar antes/depois da migração e em mudanças relevantes da Gaara. Qualquer capacidade removida ou alterada deve ser documentada e aprovada.

### 10.3 Nova posição no ecossistema

A skill será distribuída como `builtin/gaara-security` (ID provisório) e associada ao agente `builtin/security`. A skill continua reutilizável por outros agentes, se o usuário decidir associá-la.

O agente Security terá instruções de papel e delegação; as capacidades especializadas ficam no conteúdo da skill, evitando duplicação de instruções.

### 10.4 Licença e histórico

Antes de publicação pública:

- Confirmar titularidade e licença da skill.
- Identificar e atribuir materiais de terceiros.
- Fazer varredura de segredos no conteúdo atual e no histórico do repositório.
- Revisar arquivos `.env`, tokens, URLs privadas e dados sensíveis.
- Não reescrever histórico Git sem autorização explícita; se necessário, planejar limpeza com cuidado.
- Confirmar que a licença do framework é compatível com os conteúdos distribuídos.

---

## 11. Custo de contexto e `doctor`

O Core deve ajudar o usuário a entender quanto conteúdo poderá ser enviado ao host por agente/perfil.

`gaara doctor --context` deverá estimar:

- Tamanho das instruções do agente.
- Tamanho de cada `SKILL.md` associada.
- Total aproximado por agente.
- Total aproximado por perfil.
- Skills que mais contribuem para o volume.

Usar tokenizer específico do modelo/host quando disponível. Caso contrário, apresentar estimativa aproximada (por exemplo, caracteres/4), claramente identificada como aproximação e não como medição exata de tokens. Não somar indiscriminadamente skills que o host carrega sob demanda; respeitar o comportamento real descoberto no spike.

---

## 12. Manifestos e contratos

### 12.1 Manifesto de agente

Campos mínimos conceituais:

- `schema_version`
- `id`
- `name`
- `version` (ou versão local declarada)
- `description`
- `prompt`/referência a `PROMPT.md`
- `author` (opcional)
- `license` (opcional, mas recomendado)
- `tags`
- `accepted_skill_tags`
- `tools`/`capabilities`
- `permissions` (declarativas; não equivalem a sandbox)
- `required_skills`
- `recommended_skills`
- `routing`/critérios de delegação, quando aplicável
- `compatibility.hosts`
- `community.discussion_url` (campo opcional reservado para uso futuro; ignorado no MVP)

### 12.2 Manifesto de skill

Campos mínimos conceituais:

- `schema_version`
- `id` (opcional para drop-in local sem manifesto; gerado no registro local)
- `name`
- `version` (opcional para skill local sem manifesto)
- `description`
- `entrypoint` (padrão `SKILL.md`)
- `tags`
- `files` e `scripts`, quando houver manifesto
- `permissions`/requisitos declarados
- `compatibility.hosts`
- `author` e `license`, quando conhecidos
- `community.discussion_url` (opcional/reservado; ignorado no MVP)

### 12.3 Formatos

- YAML para manifestos e perfis editáveis por humanos.
- JSON Schema publicado para interoperabilidade e validação externa.
- Pydantic como implementação de referência em Python.
- `SKILL.md` preservado como formato principal das instruções de skill.
- Lockfile em formato estruturado e canônico, definido no spike/contrato.

O manifesto é obrigatório para agentes locais próprios e opcional para skills drop-in locais.

### 12.4 Versionamento de schema

Schema e versão do pacote são conceitos diferentes. Mudança incompatível exige incremento do `schema_version` e migração documentada. O Core deve rejeitar schemas desconhecidos com mensagem clara.

---

## 13. Estrutura de repositório proposta

Estrutura indicativa; refinar após o spike e os contratos.

```text
gaara-framework/
├── pyproject.toml
├── README.md
├── LICENSE
├── CHANGELOG.md
├── docs/
│   ├── PROJECT_SPEC.md
│   ├── ARCHITECTURE.md
│   ├── SPEC.md                  # agentes, skills, manifestos, tags e perfis
│   ├── SECURITY_MODEL.md
│   ├── OPENCODE_SPIKE.md
│   ├── GAARA_MIGRATION.md
│   └── ROADMAP.md
├── src/
│   └── gaara/
│       ├── models/
│       ├── discovery/
│       ├── manifest/
│       ├── resolver/
│       ├── store/
│       ├── profiles/
│       ├── lockfile/
│       ├── security/
│       ├── adapters/
│       │   ├── base.py
│       │   └── opencode/
│       ├── context_report/
│       └── cli/
├── packages/
│   ├── agents/
│   │   ├── orchestrator/
│   │   ├── explorer/
│   │   ├── implementer/
│   │   ├── security/
│   │   └── tester/
│   └── skills/
│       ├── gaara-security/
│       ├── codebase-research/
│       ├── coding-standards/
│       ├── verification/
│       └── test-strategy/
├── schemas/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/
│   ├── golden/
│   └── fixtures/
└── .github/
    └── workflows/
```

Pacotes instalados e extensões dos usuários ficam fora do repositório de código, em diretórios de configuração/dados global ou por projeto. O repositório contém somente componentes oficiais e fixtures de teste.

---

## 14. Tecnologias propostas

| Tecnologia | Uso |
|---|---|
| Python 3.12+ | Core e CLI |
| Pydantic | Modelos e validação de manifestos/configurações |
| PyYAML | YAML de perfis e manifestos |
| Typer | CLI |
| Rich | Saída de terminal e relatórios |
| hashlib | SHA-256 e integridade |
| packaging | Comparação/validação de versões quando aplicável |
| pytest | Testes |
| Ruff | Lint e formatação |
| JSON Schema | Contratos interoperáveis |

Não introduzir banco de dados, Redis, Docker ou backend sem requisito demonstrado. Começar com arquivos, snapshots, índices locais e lockfile.

**Sistema operacional do MVP:** Linux. O ambiente de referência será Ubuntu 24.04 (x86_64), com CI em Linux. macOS e Windows ficam fora da matriz de suporte inicial. Essa escolha permite definir claramente XDG, permissões POSIX, bit executável, symlinks e locks via `fcntl`; suporte a outros sistemas exige revisão explícita desses mecanismos.

**Escrita concorrente:** estado, perfis, registros de auditoria e lockfile usam `fcntl.flock` e escrita atômica (`tempfile` no mesmo filesystem → flush/fsync → `os.replace` → fsync do diretório). Comandos concorrentes não podem sobrescrever atualizações uns dos outros. Implementar testes com dois processos concorrentes e timeout de lock.

---

## 15. Roadmap revisado

### Fase 0A — Spike OpenCode e inventário da Gaara

**Objetivo:** reduzir os dois maiores riscos antes de definir contratos completos.

Entregáveis:

1. Identificar versão instalada do OpenCode e sua documentação correspondente.
2. Criar manualmente um agente mínimo e uma skill mínima.
3. Validar descoberta/ativação/execução real e mapear arquivos/caminhos.
4. Registrar limitações de permissões, skills, ferramentas e comandos.
5. Inventariar integralmente a skill Gaara existente.
6. Criar primeiros golden scenarios para as capacidades de segurança.
7. Revisar origem, licença, histórico e segredos do repositório existente.
8. Testar se skills podem ser escopadas por agente; registrar suporte nativo, fallback por prompt ou limitação global.
9. Registrar status do nome/marca como decisão pendente, sem bloquear desenvolvimento local.

Critério de conclusão: prova reproduzível de agente + skill no OpenCode, resultado documentado sobre escopo de skills por agente e inventário de migração revisado.

### Fase 0B — Contratos mínimos e decisões

Produzir documentação suficiente para começar a implementação, sem fragmentar contratos relacionados:

- `PROJECT_SPEC.md`
- `ARCHITECTURE.md`
- `SPEC.md` — contrato consolidado de agente, skill, manifesto, tags, perfil e hash
- `SECURITY_MODEL.md`
- `OPENCODE_SPIKE.md`
- `GAARA_MIGRATION.md`
- `ROADMAP.md`

O `SPEC.md` substitui `AGENT_SPEC.md`, `SKILL_SPEC.md` e `MANIFEST_SPEC.md` como fonte única de contratos, evitando divergência entre documentos. Registrar decisões sobre confiança de projeto, política monotônica, IDs, hash canônico, limites de snapshot, snapshot/store, symlinks, perfis, lockfile, estado de confiança e versão fixada do OpenCode.

Critério de conclusão: contratos mínimos implementáveis, decisões pendentes explicitadas e evidência do spike incorporada.

### Fase 0C — Vertical slice OpenCode

**Objetivo:** provar o fluxo mais arriscado antes de construir o Core completo.

Implementar um protótipo pequeno (script ou CLI mínima), sem perfis completos e sem scanner completo, que:

1. Descubra uma skill em diretório drop-in global.
2. Execute `skill enable` para snapshotar a skill.
3. Calcule hash com limites e bit executável.
4. Rode scan mínimo e mostre resumo/consentimento.
5. Gere configuração/artefato a partir do snapshot aprovado.
6. Confirme que o OpenCode reconhece o artefato na versão fixada.
7. Registre se associação de skills por agente é isolada ou apenas lógica/referencial.

Critério de conclusão: vertical slice reproduzível e decisões técnicas do `SPEC.md` ajustadas com base na implementação real. Se o host não suportar escopo por agente, documentar claramente o plano B e suas limitações antes de avançar.

### Fase 1 — Core, descoberta e store

Implementar:

- Modelos Pydantic e parser/validador.
- Descoberta drop-in de skills.
- Descoberta/importação de agentes locais com manifesto obrigatório.
- IDs namespaced e resolução de colisões.
- Validação de caminhos e rejeição de symlinks.
- Snapshot determinístico para store content-addressed, com limites de arquivos/bytes/profundidade.
- SHA-256 canônico incluindo bit executável.
- Escrita atômica e lock de processo para store, estado e lockfile.
- Metadados locais para skills sem manifesto.
- Detecção de `.git`/remote para proveniência incerta.
- Gate de confiança antes de ler `.gaara/` de projeto.

Testes: manifesto válido/inválido, skill sem manifesto, colisões, symlinks, path traversal, limites de snapshot, bit executável alterando hash, hash determinístico, alteração de conteúdo, confiança de projeto e gravações concorrentes/atômicas.

Critério: descobrir, snapshotar, listar e validar agentes/skills sem depender de host.

### Fase 2 — Perfis, relações e resolver

Implementar:

- Perfis globais e por projeto.
- Estado instalado/descoberto/ativo/desativado.
- Associações skill↔agente.
- `accepted_skill_tags` e tags de skill.
- `skill list --agent <id>` com skills atribuídas e candidatas.
- Precedência e validação de referências.
- Gate de confiança para configuração e drop-ins de projeto.
- Merge monotônico: configuração de projeto só endurece política.
- Verificação de dependências antes de ativar/remover.

Critério: alternar perfis sem reinstalar componentes e obter sugestões de skills sem associação automática.

### Fase 3 — Security Engine essencial

Implementar:

- Scanner estático de `SKILL.md`, `agent.yaml`, `PROMPT.md`, manifestos e arquivos do snapshot.
- Análise de ferramentas/permissões solicitadas por agentes, inclusive acesso amplo a shell, escrita, rede e MCP.
- Unicode invisível, prompt injection suspeito, comandos de alto risco, scripts, acesso a segredos, rede/exfiltração e escrita/exclusão.
- Relatório JSON e saída Rich.
- Estado de auditoria ligado ao hash, scanner e regras; reavaliação automática após atualização de regras.
- Reaprovação somente se houver achados novos/mais graves ou ampliação relevante de permissões (além de mudança do hash).
- Scan obrigatório para skills e agentes locais; resumo obrigatório na primeira ativação.
- Modo `strict` configurável.
- Proveniência `unknown` e aprovação explícita para componentes de projeto após `project trust`.
- Bloqueio/re-auditoria quando o conteúdo mudar.

Critério: auditar snapshots, mostrar evidências e não executar scripts.

### Fase 4 — CLI e `doctor`

Implementar comandos principais para init, list, project trust/untrust/status, agent add/enable/disable/remove, skill add/refresh/enable/disable/assign/unassign/remove, audit, profile, validate e doctor. `skill enable` de item descoberto executa automaticamente snapshot, scan, resumo e confirmação; `skill add` é reservado à importação explícita de caminhos fora dos diretórios drop-in.

Adicionar `doctor --context` com estimativa por agente/perfil. A estimativa deve ser identificada como aproximada se não houver tokenizer correspondente.

Critério: usuário consegue gerenciar a composição por CLI; YAML editado diretamente é validado e reconciliado.

### Fase 5 — OpenCode Adapter

Implementar com base nas evidências do spike:

- Mapeamento de agentes e skills.
- Associação de skills por agente conforme resultado do spike; declarar se o host oferece isolamento nativo, referência por prompt ou apenas descoberta global.
- Geração a partir dos snapshots auditados.
- `install --host opencode --dry-run`.
- `install --host opencode` idempotente.
- Inventário/marcadores de arquivos gerenciados.
- Backup e preservação de arquivos pessoais.
- `uninstall --host opencode` seguro.
- `doctor --host opencode` com detecção de drift.
- Matriz de compatibilidade e teste de contrato para versão fixa do OpenCode no CI.

Critério: só componentes habilitados no perfil são disponibilizados; o uninstall remove somente artefatos inalterados e gerenciados.

### Fase 6 — Starter pack e migração da Gaara

Incluir cinco agentes:

- Orchestrator.
- Explorer.
- Implementer.
- Security.
- Tester.

Incluir cinco skills:

- `gaara-security`.
- `codebase-research`.
- `coding-standards`.
- `verification`.
- `test-strategy`.

Associações obrigatórias do starter:

- Explorer → `codebase-research`.
- Implementer → `coding-standards`.
- Security → `gaara-security`.
- Tester → `verification`, `test-strategy`.
- Orchestrator → sem skill obrigatória.

Executar golden tests LLM sob demanda antes/depois da migração, com rubrica e execução repetida N de K. No CI padrão, validar somente estrutura dos cenários e fixtures. Preservar capacidades relevantes e documentar qualquer desvio.

Critério: cada skill inicial tem consumidor claro; cada agente é instalável/ativável individualmente; funções da Gaara são preservadas pelos cenários de aceitação.

### Fase 7 — Qualidade, documentação e release MVP

- Testes unitários e de integração.
- Testes do scanner com fixtures benignas e maliciosas para skills e agentes.
- Testes de confiança de projeto clonado e política monotônica.
- Testes de TOCTOU, symlink, path traversal, limites de snapshot, bit executável, concorrência, drift e uninstall.
- CI com Ruff, type checking se adotado, pytest, validação de schemas e teste de contrato OpenCode.
- Documentação de instalação, perfis, criação de agentes/skills locais, auditoria e limitações.
- Revisão de licença, atribuições, histórico e segredos.

Critério: critérios de aceite do MVP atendidos e release local/experimental documentado.

### Pós-MVP

1. Designer + skills UI/UX/Accessibility/Design System.
2. Git Manager + Git Safe/Conventional Commits.
3. Overrides, forks, atualização via Git, diff e rollback.
4. Website estático de documentação e vitrine do pacote oficial.
5. Registry remoto estático, se houver necessidade real.
6. Fontes comunitárias e processos de contribuição.
7. Claude Code/Codex adapters.
8. Experimento de tradução PT→EN.
9. Runtime próprio, somente após estabilização dos contratos.

---

## 16. Testes, qualidade e CI

### 16.1 Testes do Core

- Parsing e validação de agentes e skills.
- Descoberta de `.gaara/` bloqueada até confiança explícita.
- Configuração de projeto incapaz de relaxar a política global.
- Limites de snapshot e hash sensível ao bit executável.
- Escrita atômica, file lock e concorrência entre processos.
- Comportamento validado no Linux/Ubuntu 24.04 de referência.
- Skills sem manifesto.
- IDs e namespaces.
- Hash canônico e store content-addressed.
- Resolver de tags e associações.
- Perfis e precedência.
- Estado de instalação/ativação.
- Detecção de alteração de origem/snapshot.

### 16.2 Testes de segurança

- Comandos suspeitos e scripts.
- Unicode invisível.
- Prompt injection de teste.
- Referência a segredos e arquivos sensíveis.
- Caminho traversal.
- Symlink para dentro e fora da pasta (ambos devem ser rejeitados no MVP).
- `.git` com remote: registrar proveniência incerta sem copiar `.git`.
- `.gaara/` em projeto clonado: nenhuma descoberta/leitura antes de `project trust`.
- Projeto confiado: componentes continuam `unknown` e passam por scanner/aprovação.
- Configuração de projeto tentando desligar strict/scanner: rejeitar ou aplicar política global mais restritiva.
- Agente pedindo `bash`, rede, escrita ampla ou MCP: apresentar achado/resumo de permissões.
- Atualização do scanner sem achados novos: reavaliar sem exigir aprovação repetida.
- Achado novo/mais grave ou permissão ampliada: exigir nova decisão.
- Alteração do snapshot após auditoria: instalação deve bloquear.
- Script jamais executado durante descoberta, importação ou auditoria.

### 16.3 Testes do adaptador

- Geração de agente e skill.
- Perfil com agente/skill desativado.
- Repetição idempotente.
- Dry-run sem escrita.
- Inventário de arquivos gerenciados.
- Drift por edição manual.
- Uninstall preservando arquivos alterados.
- Contrato com versão exata de OpenCode fixada no CI.
- Resultado do escopo por agente: testar que comportamento real corresponde ao declarado (`native_per_agent`, `prompt_referenced`, `global_only` ou `unsupported`).

### 16.4 Golden tests da Gaara

Criar conjunto versionado de cenários representativos antes da migração. Avaliar presença de categorias críticas, evidências, severidade e limites. Não comparar texto literal de respostas de modelo.

- CI padrão: valida schema, estrutura, metadados, fixtures e rubricas; não chama LLM.
- Execução sob demanda: roda cada cenário K vezes, avalia com rubrica e registra resultado N/K, falhas críticas, modelo e parâmetros.
- Limiares mínimos e K devem ser definidos depois do inventário da skill; critérios críticos de segurança não podem ser compensados por média geral.

Executar antes/depois da migração e em mudanças substanciais da skill, fora do CI padrão por custo e não determinismo.

### 16.5 CI

- Ruff.
- Pytest.
- Type checking, se adotado.
- Validação de manifestos e perfis.
- Testes do Security Engine.
- Teste de contrato OpenCode fixado.
- Verificação de arquivos gerados e ausência de segredos.
- Validação estrutural dos golden scenarios; testes LLM sob demanda, nunca no CI padrão.

---

## 17. Critérios mensuráveis de aceite do MVP

O MVP será considerado funcional quando:

1. O Core valida agentes e skills por contratos documentados.
2. Uma skill com `SKILL.md` colocada em diretório drop-in é descoberta automaticamente.
3. Uma skill sem manifesto recebe metadados mínimos sem alteração da origem.
4. Um agente local próprio pode ser importado a partir de `agent.yaml` + `PROMPT.md`.
5. Agentes e skills podem ser instalados, ativados e removidos independentemente.
6. Uma skill pode ser associada a múltiplos agentes.
7. `skill list --agent <id>` apresenta atribuídas e candidatas por tags.
8. O scanner audita skills e agentes; analisa `SKILL.md`, `agent.yaml`, `PROMPT.md`, arquivos auxiliares e permissões solicitadas.
9. O scanner mostra resumo obrigatório de achados/permissões na primeira ativação de skill ou agente local e suporta modo estrito.
10. `.gaara/` de projeto não é lido nem descoberto antes de `project trust`; confiar no projeto não aprova componentes.
11. Configuração de projeto só pode endurecer a política, nunca desligar scanner, reduzir exigências ou ampliar permissões.
12. O scanner rejeita symlinks, path traversal e arquivos especiais no MVP.
13. O host recebe exatamente o snapshot cujo hash foi auditado/aprovado; mudança de hash bloqueia geração até refresh/re-auditoria.
14. `doctor` detecta `modified_since_audit`, drift do host e apresenta estimativa de contexto por perfil/agente.
15. `install --dry-run` não modifica arquivos; `uninstall --host opencode` preserva artefatos editados manualmente.
16. O adaptador suporta uma versão de OpenCode explicitamente fixada e coberta por teste de contrato no CI.
17. O resultado sobre escopo de skills por agente é documentado e não é apresentado como isolamento quando o host só oferece descoberta global.
18. O starter pack tem cinco agentes e cinco skills, com associações coerentes e nenhum componente inicial órfão.
19. Golden scenarios possuem rubricas; CI valida estrutura sem chamar LLM; regressão LLM é executada sob demanda com resultados N/K.
20. Snapshot respeita limites configurados e hash muda quando o bit executável muda.
21. Escritas de estado/lockfile são atômicas e testes concorrentes não perdem atualizações.
22. Linux é o único sistema operacional declarado como suportado no MVP.
23. Nenhum script de skill é executado automaticamente.
24. Testes unitários, integração e segurança cobrem os principais fluxos.
25. Licenças, atribuições, histórico e segredos da skill original foram revisados antes de qualquer publicação pública.

---

## 18. Decisões em aberto

O agente de implementação deve resolver e documentar, com justificativa:

1. Nome definitivo, marca, domínio, organização GitHub e nome do comando CLI. GAARA é codinome até a verificação.
2. Se a expansão “General Agent Architecture for Reasoning & Automation” agrega valor ou é apenas um backronym. Não é obrigatório manter a expansão.
3. Caminhos globais/projeto finais e registro de `project trust`, respeitando XDG e escopo Linux.
4. Impressão de identidade do projeto usada para vincular confiança local.
5. Schema consolidado em `SPEC.md` para agentes, skills, manifestos, perfis, tags e hashes.
6. Contrato do hash canônico, incluindo arquivos ignorados, normalização de caminhos, bit executável e limites.
7. Formato do lockfile/estado e implementação de locks e gravação atômica.
8. Matriz e versão fixada do OpenCode após spike.
9. Capacidade real do OpenCode para limitar skills por agente e fallback selecionado.
10. Regras/severidades do scanner para prompts de agentes e ferramentas/permissões amplas.
11. Algoritmo de comparação de achados quando scanner/regras forem atualizados.
12. Defaults do modo balanced e strict; configuração de projeto nunca pode relaxar política.
13. Política de instalação de agentes locais e formato mínimo de `agent.yaml`/`PROMPT.md`.
14. Licença do framework e compatibilidade com a skill Gaara e materiais de terceiros.
15. Varredura de segredos e eventual limpeza do histórico Git.
16. Limiar N/K e rubrica dos golden tests LLM sob demanda, após inventário dos cenários.
17. Vocabulário oficial inicial de tags e política de tags locais livres.

Decisões que não bloqueiam o MVP devem ser adiadas explicitamente, em vez de inventar infraestrutura antecipadamente.

## 19. Instruções para o agente implementador

Atue como engenheiro de software responsável por transformar este plano em um produto funcional, mantendo entregas pequenas, verificáveis e documentadas.

1. Leia integralmente este documento.
2. Inspecione o repositório e o ambiente atual antes de criar ou alterar arquivos.
3. Trate Linux como único alvo do MVP e registre distribuição/arquitetura efetivamente testadas.
4. Não presuma a estrutura ou as capacidades do OpenCode: execute o spike e registre versão e evidências.
5. No spike, teste explicitamente se skills podem ser limitadas por agente; se não, implemente/registre o fallback e a limitação real.
6. Localize a skill Gaara existente; não a mova, apague ou reescreva antes do inventário.
7. Crie golden scenarios com rubrica antes da migração; não execute chamadas LLM no CI padrão.
8. Faça revisão de licenças, atribuição e segredos antes de propor publicação pública.
9. Não leia nem descubra conteúdo de `.gaara/` de projeto antes de confiança explícita do usuário. A confiança não aprova conteúdo.
10. Garanta que configuração de projeto só possa endurecer segurança.
11. Audite agentes e skills; para agentes, inclua manifesto, prompt e resumo das ferramentas/permissões solicitadas.
12. Comece por Fase 0A, 0B e vertical slice 0C; não implemente todo o roadmap em uma única execução.
13. Não execute scripts de skills durante descoberta, importação, instalação ou auditoria.
14. Não permita que o adaptador leia a pasta de origem viva depois da auditoria; use o snapshot do store.
15. Aplique limites de snapshot, hash com bit executável, locks e gravações atômicas.
16. Não invente capacidades de segurança/isolamento que o host não oferece.
17. Não sobrescreva arquivos pessoais ou faça operações Git destrutivas.
18. Ao final de cada fase, informe arquivos criados/alterados, decisões, testes executados, resultados, limitações e próximos passos.
19. Se encontrar conflito entre este plano e o estado real do repositório, apresente evidências e proponha a menor alteração compatível com os princípios.

### Primeira tarefa

Executar apenas:

- Spike técnico no OpenCode instalado, incluindo isolamento de skills por agente.
- Inventário da skill Gaara atual.
- Primeiros golden scenarios e rubrica de avaliação.
- Revisão inicial de licença/histórico/segredos.
- Proposta do gate `project trust` e da política monotônica.
- Especificação consolidada em `SPEC.md` e proposta de diretórios.

Depois da Fase 0B, executar o vertical slice 0C. Não iniciar Registry remoto, marketplace comunitário, website completo, outros hosts ou runtime próprio.

## 20. Referências de estudo

As referências servem para observar conceitos e formatos, não para copiar código ou contratos sem análise de licença e compatibilidade:

- OpenCode: https://opencode.ai/docs/
- Oh My OpenCode Slim: https://ohmyopencodeslim.com/
- Marketplace do Oh My OpenCode Slim: https://ohmyopencodeslim.com/marketplace
- Skills do Oh My OpenCode Slim: https://ohmyopencodeslim.com/skills
- Marketplace analisado: https://github.com/alvinunreal/oh-my-opencode-marketplace

---

## Encerramento

O GAARA deve começar como um **esqueleto de composição confiável**: Core pequeno, CLI clara, perfis, agentes selecionáveis, skills drop-in, auditoria proporcional e um adaptador OpenCode validado na prática.

A skill de segurança existente será preservada e passará a ser consumida pelo agente Security. O starter pack terá consumidores claros para todas as skills. Usuários poderão adicionar skills próprias e agentes locais sem alterar o Core. A comunidade, o Registry, o site de catálogo e outros hosts poderão ser adicionados depois, quando houver base estável e necessidade comprovada.

A prioridade não é construir muitas funcionalidades. É provar que o caminho **descobrir → snapshotar → auditar → associar → ativar → gerar para o OpenCode → detectar drift** funciona de ponta a ponta, de forma reproduzível e segura.
