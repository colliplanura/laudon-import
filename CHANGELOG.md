# Changelog

Todas as mudanças relevantes neste projeto serão documentadas aqui.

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
