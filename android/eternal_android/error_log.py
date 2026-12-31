"""Log acessível em Documentos/Eternal Cart.

Pedido do Juan (29/12/2026): os logs ficam numa pasta dentro de
Documentos, porque não há mais acesso à pasta Android/data pelo
gerenciador de arquivos.

Correção após o teste no aparelho (29/12/2026, "Não foram pra
documents"): a primeira versão tinha dois erros que faziam a
inserção ser recusada em silêncio --

1. usava os NOMES das constantes Java como chaves do ContentValues
   ("DISPLAY_NAME", "RELATIVE_PATH", ...). Os nomes reais das
   colunas são "_display_name", "relative_path", "mime_type",
   "is_pending". Aqui as colunas são lidas das constantes reais
   (MediaStore.MediaColumns via autoclass), com os valores reais
   como reserva, nunca os nomes das constantes;
2. inseria na coleção Downloads com RELATIVE_PATH
   "Documents/Eternal Cart". A coleção Downloads só aceita o
   diretório primário Download. Para Documentos usa-se a coleção
   genérica de arquivos, MediaStore.Files.getContentUri("external"),
   que aceita os diretórios primários Download e Documents, com
   MIME text/plain.

Em API 26-28, onde RELATIVE_PATH não existe, o caminho direto
/sdcard/Documents/Eternal Cart funciona com WRITE_EXTERNAL_STORAGE
limitada a maxSdkVersion 28 no manifesto.

Se Documentos falhar, o motivo exato vai para o logcat, para o
arquivo de fallback e para a fala da primeira tela/erro: o jogador
nunca fica sem saber onde o log caiu. Log nunca derruba o app.
"""

from __future__ import annotations

import datetime
import logging
import os
import traceback
from typing import Callable, Optional

log = logging.getLogger("eternal_android.error")

PACKAGE = "org.eternalcart.eternalcart"
ERROR_FILENAME = "eternal-cart-erro.txt"
SESSION_FILENAME = "eternal-cart-log.txt"
DOCUMENTS_FOLDER = "Eternal Cart"
# RELATIVE_PATH do MediaStore usa os nomes em inglês do sistema;
# no aparelho em português a pasta aparece como Documentos.
DOCUMENTS_RELATIVE_PATH = f"Documents/{DOCUMENTS_FOLDER}"
DISPLAY_DIR = f"Documentos/{DOCUMENTS_FOLDER}"

# Nomes REAIS das colunas MediaStore (valores das constantes Java
# MediaStore.MediaColumns / BaseColumns). Usar "DISPLAY_NAME" etc.
# como chave é o erro que o teste no aparelho pegou.
COLUMN_FALLBACKS = {
    "_ID": "_id",
    "DISPLAY_NAME": "_display_name",
    "MIME_TYPE": "mime_type",
    "RELATIVE_PATH": "relative_path",
    "IS_PENDING": "is_pending",
    "OWNER_PACKAGE_NAME": "owner_package_name",
}

# Diagnóstico da última gravação: onde caiu e, se não foi para
# Documentos, o motivo exato. A entrada usa isto para falar.
_last_status = {"path": None, "documents_error": None}


def display_path(filename: str) -> str:
    return f"{DISPLAY_DIR}/{filename}"


def is_documents_path(path: Optional[str]) -> bool:
    return bool(path) and path.startswith(DISPLAY_DIR + "/")


def last_log_status() -> dict:
    return dict(_last_status)


def log_notice_for(path: Optional[str]) -> str:
    """Frase falada dizendo onde o log ficou (ou por que não foi)."""
    if is_documents_path(path):
        return f"Log gravado em {path}."
    reason = _last_status.get("documents_error") or "motivo desconhecido"
    where = path or "nenhum arquivo"
    return (
        "Atenção: o log não foi para Documentos. "
        f"Motivo: {reason}. Ele caiu em {where}."
    )


def _sdk_int(autoclass) -> Optional[int]:
    try:
        return int(autoclass("android.os.Build$VERSION").SDK_INT)
    except Exception:
        return None


def _columns(autoclass) -> dict:
    """Colunas reais via constantes Java, com reserva correta."""
    columns = dict(COLUMN_FALLBACKS)
    try:
        media_columns = autoclass("android.provider.MediaStore$MediaColumns")
        for name in columns:
            value = getattr(media_columns, name, None)
            if isinstance(value, str) and value:
                columns[name] = value
    except Exception:
        pass
    return columns


class MediaStoreDocumentsWriter:
    """Append em Documentos/Eternal Cart via MediaStore.Files.

    Reusa o arquivo existente do próprio app (consulta por
    _display_name + relative_path + owner_package_name na mesma
    coleção Files e abre em modo "wa"); só insere um novo, com
    is_pending, quando ainda não existe. Nada de duplicar a cada
    abertura. Qualquer recusa fica em ``last_error`` com o motivo
    exato, para logcat, fallback e fala.
    """

    def __init__(self, autoclass: Optional[Callable] = None):
        self._autoclass = autoclass
        self.last_error: Optional[str] = None

    def _load_autoclass(self):
        if self._autoclass is None:
            from jnius import autoclass  # type: ignore

            self._autoclass = autoclass
        return self._autoclass

    def append(self, filename: str, text: str) -> Optional[str]:
        self.last_error = None
        try:
            autoclass = self._load_autoclass()
            sdk = _sdk_int(autoclass)
            if sdk is not None and sdk < 29:
                self.last_error = (
                    f"API {sdk}: MediaStore com relative_path exige "
                    "API 29+, usando caminho direto em Documentos"
                )
                return None
            activity = autoclass(
                "org.kivy.android.PythonActivity"
            ).mActivity
            resolver = activity.getContentResolver()
            columns = _columns(autoclass)
            # Coleção Files (content://media/external/file): aceita
            # Documents como diretório primário. A coleção Downloads
            # recusa Documents -- foi o segundo erro do teste.
            files = autoclass("android.provider.MediaStore$Files")
            collection = files.getContentUri("external")
            uri = self._find_existing(
                autoclass, resolver, collection, columns, filename
            )
            pending = False
            if uri is None:
                values = autoclass("android.content.ContentValues")()
                values.put(columns["DISPLAY_NAME"], filename)
                values.put(columns["MIME_TYPE"], "text/plain")
                values.put(columns["RELATIVE_PATH"], DOCUMENTS_RELATIVE_PATH)
                values.put(columns["IS_PENDING"], 1)
                uri = resolver.insert(collection, values)
                if uri is None:
                    self.last_error = (
                        "MediaStore.Files recusou a inserção em "
                        f"{DOCUMENTS_RELATIVE_PATH} (insert retornou null)"
                    )
                    log.error(self.last_error)
                    return None
                pending = True
            stream = resolver.openOutputStream(uri, "wa")
            if stream is None:
                self.last_error = (
                    f"openOutputStream retornou null para {filename} "
                    f"em {DOCUMENTS_RELATIVE_PATH}"
                )
                log.error(self.last_error)
                return None
            try:
                data = autoclass("java.lang.String")(text).getBytes("UTF-8")
                stream.write(data)
                stream.flush()
            finally:
                stream.close()
            if pending:
                values = autoclass("android.content.ContentValues")()
                values.put(columns["IS_PENDING"], 0)
                resolver.update(uri, values, None, None)
            return display_path(filename)
        except Exception as exc:  # log nunca derruba o app
            self.last_error = f"{type(exc).__name__}: {exc}"
            log.error(
                "MediaStore Documentos falhou para %s: %s",
                filename,
                self.last_error,
            )
            return None

    @staticmethod
    def _find_existing(autoclass, resolver, collection, columns, filename):
        cursor = None
        try:
            # O Android normaliza relative_path com barra no fim;
            # aceita as duas grafias. owner_package_name garante
            # reusar só o arquivo do próprio app, que ele pode abrir.
            cursor = resolver.query(
                collection,
                [columns["_ID"]],
                f"{columns['DISPLAY_NAME']}=? AND "
                f"({columns['RELATIVE_PATH']}=? OR "
                f"{columns['RELATIVE_PATH']}=?) AND "
                f"{columns['OWNER_PACKAGE_NAME']}=?",
                [filename, DOCUMENTS_RELATIVE_PATH,
                 DOCUMENTS_RELATIVE_PATH + "/", PACKAGE],
                None,
            )
            if cursor is not None and cursor.moveToFirst():
                row_id = cursor.getLong(0)
                content_uris = autoclass("android.content.ContentUris")
                return content_uris.withAppendedId(collection, row_id)
            return None
        finally:
            if cursor is not None:
                try:
                    cursor.close()
                except Exception:
                    pass


def direct_documents_dir() -> Optional[str]:
    """Documentos/Eternal Cart direto no disco (API 26-28)."""
    if os.path.isdir("/sdcard"):
        return os.path.join("/sdcard", "Documents", DOCUMENTS_FOLDER)
    return None


def external_files_dir() -> Optional[str]:
    """Fallback: pasta externa específica do app (Android/data)."""
    try:
        from jnius import autoclass  # type: ignore

        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        folder = activity.getExternalFilesDir(None)
        if folder is not None:
            return str(folder.getAbsolutePath())
    except Exception:
        pass
    candidate = os.path.join("/sdcard", "Android", "data", PACKAGE, "files")
    if os.path.isdir("/sdcard"):
        return candidate
    return None


def _append_to_dir(folder: str, filename: str, text: str) -> Optional[str]:
    path = os.path.join(folder, filename)
    try:
        os.makedirs(folder, exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        return path
    except OSError as exc:
        log.error("não consegui gravar %s: %s", path, exc)
        return None


def _append(
    filename: str,
    text: str,
    directory: Optional[str] = None,
    writer=None,
) -> Optional[str]:
    if directory:
        result = _append_to_dir(directory, filename, text)
        _last_status.update(path=result, documents_error=None)
        return result
    reasons = []
    # 1) Documentos públicos via MediaStore.Files (API 29+).
    mediastore = writer or MediaStoreDocumentsWriter()
    result = mediastore.append(filename, text)
    if result:
        _last_status.update(path=result, documents_error=None)
        return result
    reason = getattr(mediastore, "last_error", None)
    if reason:
        reasons.append(reason)
    # 2) Documentos direto no disco (API 26-28; em 29+ falha e cai,
    #    registrando o motivo em vez de fingir que foi).
    folder = direct_documents_dir()
    if folder:
        result = _append_to_dir(folder, filename, text)
        if result:
            result = display_path(filename)
            _last_status.update(path=result, documents_error=None)
            return result
        reasons.append(f"caminho direto {folder} recusado")
    documents_error = "; ".join(reasons) or "MediaStore indisponível"
    # 3) Fallbacks internos, com o motivo gravado no próprio arquivo.
    diagnostic = (
        f"[diagnóstico] log não foi para Documentos/Eternal Cart: "
        f"{documents_error}\n"
    )
    log.error(diagnostic.strip())
    for folder in (external_files_dir(), os.path.expanduser("~")):
        if folder:
            result = _append_to_dir(folder, filename, diagnostic + text)
            if result:
                _last_status.update(
                    path=result, documents_error=documents_error
                )
                return result
    _last_status.update(path=None, documents_error=documents_error)
    return None


def write_session_log(
    message: str, directory: Optional[str] = None, writer=None
) -> Optional[str]:
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    return _append(SESSION_FILENAME, f"[{stamp}] {message}\n", directory, writer)


def write_error_log(
    exc: BaseException, directory: Optional[str] = None, writer=None
) -> Optional[str]:
    """Grava o traceback completo; devolve onde ficou ou None."""
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    text = "".join(
        traceback.format_exception(type(exc), exc, exc.__traceback__)
    )
    path = _append(ERROR_FILENAME, f"\n[{stamp}]\n{text}", directory, writer)
    log.error("erro no Eternal Cart Android:\n%s", text)
    if path:
        log.error("traceback salvo em %s", path)
    if not is_documents_path(path):
        log.error(log_notice_for(path))
    return path
