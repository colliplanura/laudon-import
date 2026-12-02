# Changelog

Todas as mudanças relevantes neste projeto serão documentadas aqui.

## [0.3.0] - 2026-12-01

### Adicionado
- Detecção automática da porta e do AE Title do listener local nas preferências do Horos no macOS.
- Verificação da associação DICOM por C-ECHO antes dos downloads.

### Corrigido
- Estudos repetidos na mesma lista são baixados apenas uma vez, e o histórico registra somente envios completos.
- Diagnósticos de falha de associação orientam a conferir a porta e o AE Title.

## [0.2.0] - 2026-09-24

### Adicionado
- Badges, metadados do autor e do modelo LLM no README.
- Versionamento semântico formalizado para o projeto.
- Pipeline de empacotamento executável para distribuição multiplataforma.
- Scripts e workflow de release para gerar artefatos em macOS, Windows e Linux.

### Ajustado
- CLI e documentação alinhadas ao fluxo real via listener DICOM do Horos.
- Remoção do parâmetro `--horos-root` da interface ativa, mantendo compatibilidade histórica apenas como fallback não funcional.

### Corrigido
- Atualização do changelog para refletir o estado do release atual.

## [0.1.0] - 2026-09-24

### Adicionado
- Estrutura inicial do projeto em pacote Python moderno.
- CLI com argumentos para JSON, API do Laudon e listener DICOM do Horos.
- Módulos separados para seleção, HTTP, DICOM e fluxo de serviço.
- Testes unitários e de integração.
- README e documentação básica do projeto.

### Ajustado
- Remoção do comportamento legado de cópia direta no banco do Horos.
- Padronização do fluxo para listener DICOM como mecanismo principal.

### Corrigido
- Controle de estado para evitar reenvio em loops repetidos.
- Normalização de payloads de API e JSON.
