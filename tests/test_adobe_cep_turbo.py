import json
from adobe_cep_turbo import __version__
from adobe_cep_turbo.cli import main as cli_main


def test_cli_info_json(capsys):
    rc = cli_main(["--info-json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["package"] == "adobe-cep-turbo"
    assert payload["version"] == __version__

from adobe_cep_turbo import turbo


def test_media_extensions_and_module_exports():
    assert ".mp4" in turbo.MEDIA_EXTENSIONS
    assert ".wav" in turbo.MEDIA_EXTENSIONS
    assert ".psd" in turbo.MEDIA_EXTENSIONS
    assert callable(turbo._bind_nvidia_cuda_dlls)
