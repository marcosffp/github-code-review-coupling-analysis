from pathlib import Path

from revarq.adapters.extractors.npx_prefix import npx_prefix


def test_the_prefix_is_a_neutral_existing_folder_without_a_package_json() -> None:
    folder = Path(npx_prefix())

    assert folder.is_dir()
    assert not (folder / "package.json").exists()
    assert npx_prefix() == str(folder)  # estável: o cache do npx é reaproveitado
