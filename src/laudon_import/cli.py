from __future__ import annotations

import argparse
import time

from laudon_import.service import run_cycle as service_run_cycle


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Baixa estudos DICOM do Laudon e os disponibiliza no Horos")
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument("--json", help="Arquivo JSON com lista de exames")
    source_group.add_argument("--api-url", default="https://laudon.onrad.com.br/index.php", help="Endpoint da web que devolve a lista de exames")
    parser.add_argument("--session-id", help="Somente o valor do PHPSESSID da sessão já aberta no Chrome/ONRAD")
    parser.add_argument("--chrome-profile", help="Nome do perfil do Chrome usado para detectar o PHPSESSID no banco de cookies")
    parser.add_argument("--worklist-lines", type=int, default=100, help="Valor do cookie worklistLines. Padrão: 100")
    parser.add_argument("--api-body", default="action=getAttachedListPagination&module=Study", help="Corpo da requisicao POST para obter a lista do lado web")
    parser.add_argument("--cookie", help="Cookie completo da sessao, ex.: PHPSESSID=abc123; worklistLines=100")
    parser.add_argument("--loop-interval", type=int, default=120, help="Intervalo em segundos entre execucoes do ciclo. Padrão: 120")
    parser.add_argument("--once", action="store_true", help="Executa apenas uma vez e encerra; o padrão é rodar em loop de 2 minutos")
    parser.add_argument("--horos-root", help=argparse.SUPPRESS)
    parser.add_argument("--database-dir", help="Diretorio de destino dos DICOMs no Horos (opcional). Padrão: DATABASE.noindex/60000")
    parser.add_argument("--incoming-dir", action="store_true", help="Copia tambem para INCOMING.noindex")
    parser.add_argument("--username", help="Usuario basico para downloads autenticados")
    parser.add_argument("--password", help="Senha basica para downloads autenticados")
    parser.add_argument("--dry-run", action="store_true", help="Mostra o que seria baixado sem gravar nada")
    parser.add_argument("--keep-temp", action="store_true", help="Mantem a pasta temporaria de trabalho")
    parser.add_argument("--state-file", default="~/.horos_import_state.json", help="Arquivo JSON para controlar exames ja baixados")
    parser.add_argument("--reset-state", action="store_true", help="Apaga o historico de exames processados e reinicia a lista de ja baixados")
    parser.add_argument("--dicom-listener", dest="dicom_listener", action="store_true", default=True, help="Envia os arquivos DICOM para o listener DICOM do Horos")
    parser.add_argument("--no-dicom-listener", dest="dicom_listener", action="store_false", help="Desativa o listener DICOM e bloqueia a importacao")
    parser.add_argument("--dicom-host", default="127.0.0.1", help="Host do listener DICOM do Horos. Padrão: 127.0.0.1")
    parser.add_argument("--dicom-port", type=int, default=None, help="Porta do listener DICOM do Horos. Padrão: configuração AEPORT do Horos no macOS; 11112 como fallback")
    parser.add_argument("--dicom-called-ae", default=None, help="AE Title do listener. Padrão: configuração do Horos para destino local no macOS; nome do host como fallback")
    parser.add_argument("--dicom-calling-ae", default="HOROS_IMPORTER", help="AE Title local usado para enviar DICOM ao Horos")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.loop_interval < 30:
        args.loop_interval = 30

    def run_single_cycle() -> int:
        return service_run_cycle(
            json_path=args.json,
            api_url=args.api_url,
            api_body=args.api_body,
            session_id=args.session_id,
            cookie=args.cookie,
            worklist_lines=args.worklist_lines,
            chrome_profile=args.chrome_profile,
            horos_root=args.horos_root,
            database_dir=args.database_dir,
            incoming_dir=args.incoming_dir,
            username=args.username,
            password=args.password,
            dry_run=args.dry_run,
            keep_temp=args.keep_temp,
            state_file=args.state_file,
            reset_state=args.reset_state,
            dicom_listener=args.dicom_listener,
            dicom_host=args.dicom_host,
            dicom_port=args.dicom_port,
            dicom_called_ae=args.dicom_called_ae,
            dicom_calling_ae=args.dicom_calling_ae,
            once=args.once,
        )

    if args.once or args.dry_run:
        return run_single_cycle()

    print(f"Iniciando loop de sincronizacao do Horos a cada {args.loop_interval} segundos.")
    while True:
        try:
            print(f"\n--- Ciclo de sincronizacao {time.strftime('%Y-%m-%d %H:%M:%S')} ---")
            run_single_cycle()
        except SystemExit as exc:
            if str(exc):
                print(str(exc), file=__import__('sys').stderr)
            break
        except Exception as exc:
            print(f"Erro no ciclo: {exc}", file=__import__('sys').stderr)
        print(f"Aguardando {args.loop_interval} segundos para proximo ciclo...")
        time.sleep(args.loop_interval)

    return 0
