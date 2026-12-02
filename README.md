# Laudon Import

[![GitHub Repo](https://img.shields.io/badge/GitHub-colliplanura%2Flaudon--import-181717?logo=github)](https://github.com/colliplanura/laudon-import)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Version](https://img.shields.io/badge/Version-0.3.0-blue.svg)](https://github.com/colliplanura/laudon-import/releases)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Windows%20%7C%20Linux-4B8BBE?logo=windows)](https://github.com/colliplanura/laudon-import/releases)
[![Status](https://img.shields.io/badge/Status-Validated%20in%20production-success)](https://github.com/colliplanura/laudon-import)

Ferramenta para baixar estudos DICOM do portal Laudon e enviá-los ao listener DICOM do Horos usando o protocolo DICOM C-STORE.

## Autor

- Sandro Colli

## Desenvolvimento assistido por IA

- Modelo LLM: MAI-Code-1.1-Flash
- Versão do projeto: 0.3.0
- Versionamento semântico: adotado desde esta release

## Visão geral

Este projeto nasceu a partir de um script monolítico que já realizava:

- leitura de payload JSON ou resposta da API do portal Laudon;
- extração de URLs de download e autenticação;
- download de arquivos ZIP ou DICOM;
- inspeção dos arquivos DICOM;
- envio ao listener DICOM do Horos;
- controle de estado para evitar reprocessamento.

A organização atual separa essas responsabilidades em módulos Python e cria uma interface CLI moderna, com testes automatizados, documentação e empacotamento distribuível.

## Requisitos

- Python 3.10+
- Acesso ao portal Laudon com sessão válida
- Horos com listener DICOM ativado (o importador detecta `AEPORT` e `AETITLE` automaticamente no macOS)
- Opcional: `dcmtk` (`storescu`, `dcmconv`, `dcmdump`, `dcmdjpeg`) para normalização do fluxo
- Opcional: `pydicom` e `pynetdicom` para envio nativo em Python

## Instalação

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

Para instalar dependências extras de desenvolvimento e empacotamento:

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
laudon-import --json exames.json --dicom-listener
```

### 2. Via portal Laudon

```bash
laudon-import \
  --api-url "https://laudon.onrad.com.br/index.php" \
  --api-body "action=getAttachedListPagination&module=Study" \
  --cookie "PHPSESSID=SEU_COOKIE; worklistLines=100" \
  --dicom-listener
```

### 3. Detectando sessão automaticamente do Chrome

```bash
laudon-import --chrome-profile "Default" --dicom-listener
```

### 4. Execução única

```bash
laudon-import --json exames.json --once --state-file ~/.horos_import_state.json
```

### 5. Loop contínuo

```bash
laudon-import --api-url "https://laudon.onrad.com.br/index.php" --cookie "PHPSESSID=SEU_COOKIE" --loop-interval 120
```

### Porta e AE Title do Horos

Para um listener local no macOS, o importador lê `AEPORT` e `AETITLE` nas preferências do Horos. Se a porta não estiver disponível, usa `11112`; se o AE Title não estiver disponível, usa o nome do computador, limitado a 16 caracteres. Para um listener remoto, informe ambos explicitamente.

O erro `Called AE title not recognised` indica que o destino recusou o AE Title usado na associação. Confira o valor em **Horos → Preferences → Listener** e informe-o exatamente como configurado:

```bash
./laudon-import-macos --cookie "PHPSESSID=SEU_COOKIE" \
  --dicom-port 11112 \
  --dicom-called-ae "AE_DO_HOROS" --once
```

O programa mostra o host, a porta e os AE Titles e verifica a conexão por C-ECHO antes dos downloads, usando `pynetdicom` ou `echoscu`. Se nenhum deles estiver disponível, verifica no primeiro envio. Uma falha de associação interrompe o ciclo e mantém os exames pendentes. Estudos ou URLs repetidos na mesma lista são baixados uma única vez; o histórico só registra um estudo após o envio completo.

Uma resposta de download vazia, HTML ou não reconhecida como ZIP é um erro separado da associação DICOM. O programa informa o tipo e o tamanho da resposta; esse estudo permanece pendente para nova tentativa.

## Estrutura do projeto

```text
.
├── README.md
├── CHANGELOG.md
├── pyproject.toml
├── .gitignore
├── .github/
│   └── workflows/
│       └── release.yml
├── scripts/
│   └── build_release_artifacts.py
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
- O parâmetro `--horos-root` foi removido da interface principal porque não participa do fluxo ativo com listener DICOM. Ele continua aceito apenas por compatibilidade com versões legadas, mas é ignorado quando o modo listener está em uso.
- Em ambientes sem `dcmtk` ou `pynetdicom`, o envio pode falhar e a aplicação informa claramente o que falta.

## Empacotamento executável

A aplicação pode ser empacotada em executáveis para macOS, Windows e Linux por meio do workflow de release em GitHub Actions, que gera artefatos para cada plataforma automaticamente.

### Build local

```bash
python -m pip install -e '.[dev,prod]'
python scripts/build_release_artifacts.py
```

Os extras `prod` incluem `pydicom` e `pynetdicom` no executável para verificar o listener e enviar os arquivos sem depender de `storescu` externo.

### Binários gerados

- macOS: `dist/laudon-import-macos.zip`
- Windows: `dist/laudon-import-windows.zip`
- Linux (Ubuntu): `dist/laudon-import-linux.zip`

## Testes

```bash
python -m pytest -q
```

## Licença

MIT.
