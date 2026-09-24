# Laudon Import

Ferramenta para baixar estudos DICOM de um portal Laudon e enviá-los ao listener DICOM do Horos usando o protocolo DICOM C-STORE.

## Visão geral

Este projeto nasceu a partir de um script monolítico que já realizava:

- leitura de payload JSON ou resposta da API do portal Laudon;
- extração de URLs de download e autenticação;
- download de arquivos ZIP ou DICOM;
- inspeção dos arquivos DICOM;
- envio ao listener DICOM do Horos;
- controle de estado para evitar reprocessamento.

A organização atual separa essas responsabilidades em módulos Python e cria uma interface CLI moderna, com testes automatizados e documentação básica.

## Requisitos

- Python 3.10+
- Acesso ao portal Laudon com sessão válida
- Horos com listener DICOM ativado em `127.0.0.1:11112` (ou configuração equivalente)
- Opcional: `dcmtk` (`storescu`, `dcmconv`, `dcmdump`, `dcmdjpeg`) para normalização do fluxo
- Opcional: `pydicom` e `pynetdicom` para envio nativo em Python

## Instalação

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

Para instalar dependências extras de desenvolvimento:

```bash
python -m pip install -e '.[dev]'
```

Para suporte de envio DICOM com bibliotecas nativas:

```bash
python -m pip install -e '.[prod]'
```

## Uso

### 1. Via JSON local

```bash
laudon-import --json exames.json --horos-root "/Users/seu-usuario/Documents/Horos Data" --dicom-listener
```

### 2. Via portal Laudon

```bash
laudon-import \
  --api-url "https://laudon.onrad.com.br/index.php" \
  --api-body "action=getAttachedListPagination&module=Study" \
  --cookie "PHPSESSID=SEU_COOKIE; worklistLines=100" \
  --horos-root "/Users/seu-usuario/Documents/Horos Data" \
  --dicom-listener
```

### 3. Detectando sessão automaticamente do Chrome

```bash
laudon-import --chrome-profile "Default" --horos-root "/Users/seu-usuario/Documents/Horos Data" --dicom-listener
```

### 4. Execução única

```bash
laudon-import --json exames.json --once --state-file ~/.horos_import_state.json
```

### 5. Loop contínuo

```bash
laudon-import --api-url "https://laudon.onrad.com.br/index.php" --cookie "PHPSESSID=SEU_COOKIE" --loop-interval 120
```

## Estrutura do projeto

```text
.
├── README.md
├── CHANGELOG.md
├── pyproject.toml
├── .gitignore
├── src/
│   └── laudon_import/
│       ├── __init__.py
│       ├── __main__.py
│       ├── cli.py
│       ├── selectors.py
│       ├── http_client.py
│       ├── dicom.py
│       ├── paths.py
│       ├── service.py
│       └── model.py
├── tests/
│   ├── test_unit.py
│   └── test_integration.py
└── horos_import_json.py
```

## Fluxo de funcionamento

1. O projeto lê uma lista de estudos em JSON ou consulta o endpoint do portal Laudon.
2. Normaliza os itens para extrair `study_uid`, `download_url` e autenticação.
3. Baixa o estudo em ZIP ou em DICOM bruto.
4. Extrai os arquivos DICOM.
5. Envia os arquivos para o listener DICOM do Horos.
6. Registra os estudos processados no arquivo de estado para evitar reenvio repetitivo.

## Observações importantes

- A importação direta no banco do Horos foi removida como fallback. O fluxo suportado é via listener DICOM.
- O listener do Horos precisa estar em execução e aceitando associações C-STORE.
- Em ambientes sem `dcmtk` ou `pynetdicom`, o envio pode falhar e a aplicação informa claramente o que falta.

## Testes

```bash
python -m pytest -q
```

## Licença

MIT.
