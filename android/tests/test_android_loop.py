"""Loop SDL, menu por gestos e log de erro, sem aparelho (fakes)."""

import os
import sys
import tempfile
import unittest

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from eternal_android.app_loop import AndroidApp, FallbackMenu, run_loop
from eternal_android.error_log import write_error_log, write_session_log
from eternal_android.gestures import Gesture, GestureRecognizer, TouchEvent


class FakeSpeech:
    def __init__(self):
        self.spoken = []

    def speak(self, text, interrupt=False):
        self.spoken.append(text)
        return True


class FakeScreen:
    def get_size(self):
        return (1280, 720)

    def fill(self, color):
        pass

    def blit(self, *args):
        pass


class FakeEvent:
    def __init__(self, type_, **kw):
        self.type = type_
        self.__dict__.update(kw)


class FakePygame:
    QUIT = 1
    KEYDOWN = 2
    FINGERDOWN = 3
    FINGERUP = 4
    MOUSEBUTTONDOWN = 5
    MOUSEBUTTONUP = 6
    FULLSCREEN = 16
    K_ESCAPE = 27
    K_q = 113
    K_RIGHT = 1001
    K_LEFT = 1002
    K_RETURN = 13
    K_KP_ENTER = 1003
    K_BACKSPACE = 8

    def __init__(self, event_batches):
        self._batches = list(event_batches)
        self.display = self._Display()
        self.event = self._Event(self)
        self.time = self._Time()
        self.font = self._Font()
        self.mixer = self._Mixer()

    def init(self):
        pass

    class _Mixer:
        def get_init(self):
            return (22050, -16, 1)
        def init(self, **kw):
            pass
        class Sound:
            def __init__(self, buffer=None):
                pass
            def set_volume(self, v):
                pass
            def play(self):
                pass

    class _Display:
        def init(self):
            pass
        def get_desktop_sizes(self):
            return [(1280, 720)]
        def set_mode(self, size, flags=0):
            return FakeScreen()

        def set_caption(self, title):
            pass

        def flip(self):
            pass

    class _Event:
        def __init__(self, outer):
            self.outer = outer

        def get(self):
            if self.outer._batches:
                return self.outer._batches.pop(0)
            return [FakeEvent(FakePygame.QUIT)]

    class _Time:
        class Clock:
            def tick(self, fps):
                pass

    class _Font:
        def init(self):
            pass
        def SysFont(self, name, size):
            raise RuntimeError("sem fonte no fake")


def make_app():
    speech = FakeSpeech()
    app = AndroidApp(speech, GestureRecognizer(), menu=FallbackMenu())
    return app, speech


class LoopTest(unittest.TestCase):
    def test_loop_fica_aberto_ate_quit(self):
        app, speech = make_app()
        pygame = FakePygame([[], [], [FakeEvent(FakePygame.QUIT)]])
        self.assertEqual(run_loop(pygame, app), 0)
        # Primeira tela falada + anúncio do menu.
        self.assertTrue(any("TalkBack" in t for t in speech.spoken))
        self.assertTrue(any("Menu principal" in t for t in speech.spoken))

    def test_gestos_navegam_e_ativam_sem_fechar(self):
        app, speech = make_app()
        app.start()
        app.handle_gesture(Gesture.SWIPE_RIGHT)
        self.assertEqual(app.menu.current.action, "play_online")
        app.handle_gesture(Gesture.SWIPE_RIGHT)
        self.assertEqual(app.menu.current.action, "tutorial")
        app.handle_gesture(Gesture.DOUBLE_TAP)
        self.assertTrue(app.running)
        self.assertEqual(app.screen, "tutorial")
        self.assertFalse(any("ainda não está ligado" in t
                             for t in speech.spoken))
        app.handle_gesture(Gesture.SWIPE_DOWN)
        self.assertTrue(app.running)
        self.assertEqual(app.screen, "main")

    def test_sair_fecha(self):
        app, _speech = make_app()
        app.menu.index = 5  # Sair
        app.handle_gesture(Gesture.DOUBLE_TAP)
        self.assertFalse(app.running)

    def test_toque_vira_gesto_no_loop(self):
        app, _speech = make_app()
        times = iter([0.0, 0.0, 0.1, 0.1, 0.2] + [0.3 + i for i in range(20)])
        batches = [
            [FakeEvent(FakePygame.FINGERDOWN, x=0.2, y=0.5, finger_id=0)],
            [FakeEvent(FakePygame.FINGERUP, x=0.5, y=0.5, finger_id=0)],
            [FakeEvent(FakePygame.QUIT)],
        ]
        run_loop(FakePygame(batches), app, now=lambda: next(times))
        self.assertEqual(app.menu.current.action, "play_online")


class ErrorLogTest(unittest.TestCase):
    def test_traceback_gravado_em_arquivo(self):
        with tempfile.TemporaryDirectory() as folder:
            try:
                raise RuntimeError("boom de teste")
            except RuntimeError as exc:
                path = write_error_log(exc, directory=folder)
            self.assertTrue(path.endswith("eternal-cart-erro.txt"))
            with open(path, encoding="utf-8") as handle:
                content = handle.read()
            self.assertIn("RuntimeError: boom de teste", content)
            session = write_session_log("iniciando", directory=folder)
            self.assertTrue(os.path.isfile(session))


if __name__ == "__main__":
    unittest.main()


class FakeCursor:
    def __init__(self, row_id=None):
        self.row_id = row_id
        self.closed = False

    def moveToFirst(self):
        return self.row_id is not None

    def getLong(self, index):
        return self.row_id

    def close(self):
        self.closed = True


class FakeStream:
    def __init__(self, sink):
        self.sink = sink

    def write(self, data):
        self.sink.append(data)

    def flush(self):
        pass

    def close(self):
        pass


REAL_COLUMNS = {
    "_id", "_display_name", "mime_type", "relative_path",
    "is_pending", "owner_package_name",
}
WRONG_CONSTANT_NAMES = {
    "DISPLAY_NAME", "MIME_TYPE", "RELATIVE_PATH", "IS_PENDING",
    "OWNER_PACKAGE_NAME", "_ID",
}


class FakeResolver:
    """MediaStore falso ESTRITO, como o aparelho:

    - recusa nomes de constante Java como coluna (o erro real);
    - coleção Downloads só aceita diretório primário Download;
      Documents só na coleção Files (content://media/external/file);
    - consulta com coluna errada também é recusada.
    """

    def __init__(self, existing_id=None):
        self.existing_id = existing_id
        self.inserted = []
        self.updated = []
        self.opened = []
        self.written = []
        self.collections = []

    def _check_values(self, collection, values):
        keys = set(values)
        wrong = keys & WRONG_CONSTANT_NAMES
        if wrong:
            raise ValueError(f"coluna inexistente: {sorted(wrong)}")
        unknown = keys - REAL_COLUMNS
        if unknown:
            raise ValueError(f"coluna desconhecida: {sorted(unknown)}")
        relative = values.get("relative_path", "")
        primary = relative.split("/")[0] if relative else ""
        if collection.endswith("/downloads") and primary != "Download":
            raise ValueError(
                f"Primary directory {primary} not allowed for "
                "Downloads; allowed: [Download]"
            )
        if relative and collection.endswith("/file") and primary not in (
            "Download", "Documents"
        ):
            raise ValueError(
                f"Primary directory {primary} not allowed for Files; "
                "allowed: [Download, Documents]"
            )

    def query(self, collection, projection, selection, args, sort):
        self.collections.append(collection)
        self.last_query = (projection, selection, args)
        for name in WRONG_CONSTANT_NAMES:
            if name in (selection or "") or name in (projection or []):
                raise ValueError(f"coluna inexistente na consulta: {name}")
        return FakeCursor(self.existing_id)

    def insert(self, collection, values):
        self.collections.append(collection)
        self._check_values(collection, values.values)
        self.inserted.append(values.values)
        return f"{collection}/42"

    def update(self, uri, values, where, args):
        self._check_values("content://media/external/file", values.values)
        self.updated.append((uri, values.values))
        return 1

    def openOutputStream(self, uri, mode):
        self.opened.append((uri, mode))
        return FakeStream(self.written)


def fake_autoclass_factory(resolver, sdk=34):
    from eternal_android.error_log import MediaStoreDocumentsWriter  # noqa

    class FakeValues:
        def __init__(self):
            self.values = {}

        def put(self, key, value):
            self.values[key] = value

    class FakeString:
        def __init__(self, text):
            self.text = text

        def getBytes(self, charset):
            return self.text.encode("utf-8")

    class FakeDownloads:
        VOLUME_EXTERNAL_PRIMARY = "external_primary"

        @staticmethod
        def getContentUri(volume):
            return f"content://media/{volume}/downloads"

    class FakeFiles:
        @staticmethod
        def getContentUri(volume):
            return f"content://media/{volume}/file"

    class FakeMediaColumns:
        _ID = "_id"
        DISPLAY_NAME = "_display_name"
        MIME_TYPE = "mime_type"
        RELATIVE_PATH = "relative_path"
        IS_PENDING = "is_pending"
        OWNER_PACKAGE_NAME = "owner_package_name"

    class FakeActivity:
        class mActivity:
            @staticmethod
            def getContentResolver():
                return resolver

    class FakeVersion:
        SDK_INT = sdk

    class FakeContentUris:
        @staticmethod
        def withAppendedId(collection, row_id):
            return f"{collection}/{row_id}"

    classes = {
        "android.os.Build$VERSION": FakeVersion,
        "org.kivy.android.PythonActivity": FakeActivity,
        "android.provider.MediaStore$Downloads": FakeDownloads,
        "android.provider.MediaStore$Files": FakeFiles,
        "android.provider.MediaStore$MediaColumns": FakeMediaColumns,
        "android.content.ContentValues": FakeValues,
        "android.content.ContentUris": FakeContentUris,
        "java.lang.String": FakeString,
    }
    return lambda name: classes[name]


class DocumentsLogTest(unittest.TestCase):
    def test_mediastore_insere_em_documentos(self):
        from eternal_android.error_log import MediaStoreDocumentsWriter

        resolver = FakeResolver(existing_id=None)
        writer = MediaStoreDocumentsWriter(
            autoclass=fake_autoclass_factory(resolver)
        )
        path = writer.append("eternal-cart-log.txt", "sessao\n")
        self.assertEqual(path, "Documentos/Eternal Cart/eternal-cart-log.txt")
        self.assertEqual(
            resolver.inserted[0]["relative_path"], "Documents/Eternal Cart"
        )
        self.assertEqual(resolver.inserted[0]["_display_name"],
                         "eternal-cart-log.txt")
        self.assertEqual(resolver.inserted[0]["mime_type"], "text/plain")
        self.assertEqual(resolver.inserted[0]["is_pending"], 1)
        # is_pending liberado depois de escrever.
        self.assertEqual(resolver.updated[0][1]["is_pending"], 0)
        # Coleção Files, nunca Downloads (que recusa Documents).
        self.assertTrue(resolver.collections)
        self.assertTrue(
            all(c.endswith("/file") for c in resolver.collections)
        )
        projection, selection, args = resolver.last_query
        self.assertEqual(projection, ["_id"])
        self.assertIn("_display_name=?", selection)
        self.assertIn("relative_path=?", selection)
        self.assertIn("owner_package_name=?", selection)
        self.assertIn("org.eternalcart.eternalcart", args)
        self.assertEqual(b"".join(resolver.written), b"sessao\n")

    def test_mediastore_reusa_sem_duplicar(self):
        from eternal_android.error_log import MediaStoreDocumentsWriter

        resolver = FakeResolver(existing_id=7)
        writer = MediaStoreDocumentsWriter(
            autoclass=fake_autoclass_factory(resolver)
        )
        writer.append("eternal-cart-erro.txt", "erro\n")
        writer.append("eternal-cart-erro.txt", "erro2\n")
        self.assertEqual(resolver.inserted, [])
        self.assertEqual(len(resolver.opened), 2)
        self.assertTrue(all(mode == "wa" for _uri, mode in resolver.opened))

    def test_api_antiga_nao_usa_mediastore(self):
        from eternal_android.error_log import MediaStoreDocumentsWriter

        resolver = FakeResolver()
        writer = MediaStoreDocumentsWriter(
            autoclass=fake_autoclass_factory(resolver, sdk=28)
        )
        self.assertIsNone(writer.append("eternal-cart-log.txt", "x\n"))
        self.assertEqual(resolver.inserted, [])

    def test_fake_recusa_erros_antigos(self):
        # Prova que o fake pega a regressão: nomes de constante e
        # Documents na coleção Downloads são recusados como no
        # aparelho, e o writer registra o motivo exato.
        resolver = FakeResolver()

        class FakeValues:
            def __init__(self, values):
                self.values = values

        with self.assertRaises(ValueError):
            resolver.insert(
                "content://media/external/file",
                FakeValues({"DISPLAY_NAME": "x.txt"}),
            )
        with self.assertRaises(ValueError):
            resolver.insert(
                "content://media/external_primary/downloads",
                FakeValues({
                    "_display_name": "x.txt",
                    "relative_path": "Documents/Eternal Cart",
                }),
            )

    def test_fallback_registra_motivo_e_aviso_falado(self):
        from unittest import mock

        from eternal_android import error_log

        class BrokenWriter:
            last_error = "IllegalArgumentException: Primary directory"

            def append(self, filename, text):
                return None

        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(
                error_log, "direct_documents_dir", return_value=None
            ), mock.patch.object(
                error_log, "external_files_dir", return_value=folder
            ):
                path = write_session_log("iniciando", writer=BrokenWriter())
            self.assertTrue(os.path.isfile(path))
            with open(path, encoding="utf-8") as handle:
                content = handle.read()
            self.assertIn("log não foi para Documentos", content)
            self.assertIn("Primary directory", content)
            notice = error_log.log_notice_for(path)
            self.assertIn("não foi para Documentos", notice)
            self.assertIn("Primary directory", notice)
            self.assertIn(path, notice)

    def test_primeira_tela_fala_onde_log_ficou(self):
        speech = FakeSpeech()
        app = AndroidApp(
            speech,
            GestureRecognizer(),
            menu=FallbackMenu(),
            log_notice="Atenção: o log não foi para Documentos.",
        )
        app.start()
        self.assertTrue(
            any("não foi para Documentos" in t for t in speech.spoken)
        )

    def test_fallback_quando_documentos_falha(self):
        class BrokenWriter:
            def append(self, filename, text):
                return None

        with tempfile.TemporaryDirectory() as folder:
            # Sem /sdcard neste ambiente, o fallback interno assume;
            # aqui prova-se que write_* aceita writer e não quebra.
            path = write_session_log(
                "iniciando", directory=folder, writer=BrokenWriter()
            )
            self.assertTrue(os.path.isfile(path))
