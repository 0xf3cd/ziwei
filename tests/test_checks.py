"""开发检查必须发现的失败。"""

import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
from collections.abc import Sequence
from doctest import DocTestParser
from importlib.metadata import distribution
from pathlib import Path
from zipfile import ZipFile

import pytest
from markdown_it import MarkdownIt
from packaging.specifiers import SpecifierSet

from tests import artifact_builders
from tools import artifacts, check, consumption
from tools.artifacts import (
  built_artifacts,
  check_sdist,
  check_wheel,
  source_members,
)
from tools.check import check_documents, check_examples, document_errors
from tools.knowledge_reference import check_knowledge_reference
from ziwei.knowledge import load_catalog
from ziwei.knowledge.model import KnowledgeEntry

PKG_INFO = "Name: ziwei\nVersion: 0.0.0\n"
SOURCE = (
  "pyproject.toml",
  "src/ziwei/__init__.py",
  "src/ziwei/py.typed",
  "tools/check.py",
  "tests/unit/test_nested.py",
  ".github/workflows/checks.yml",
  ".github/workflows/release.yml",
)


def _documented_chart(document: Path) -> object:
  namespace: dict[str, object] = {}
  for example in DocTestParser().get_examples(document.read_text(encoding="utf-8")):
    exec(example.source, namespace)
    if "chart" in namespace:
      return namespace["chart"]
  raise ValueError(f"No chart example in {document.name}")


def _check_readme_chart_example(root: Path) -> None:
  from ziwei.chart import ZiweiChart

  readme = _documented_chart(root / "README.md")
  guide = _documented_chart(root / "docs/chart.md")
  assert isinstance(readme, ZiweiChart) and isinstance(guide, ZiweiChart)
  assert readme == guide, "README and chart guide must execute the same chart input"


@pytest.mark.usefixtures("unload_celestial")
def test_same_input_check_rejects_a_changed_readme_example(tmp_path: Path) -> None:
  (tmp_path / "docs").mkdir()
  for document in ("README.md", "docs/chart.md"):
    shutil.copyfile(check.ROOT / document, tmp_path / document)
  _check_readme_chart_example(tmp_path)
  readme = tmp_path / "README.md"
  original = readme.read_text(encoding="utf-8")
  assert original.count("gender=Gender.女") == 1
  readme.write_text(original.replace("gender=Gender.女", "gender=Gender.男"), encoding="utf-8")
  with pytest.raises(AssertionError, match="same chart input"):
    _check_readme_chart_example(tmp_path)


def _check_development_document_links(root: Path) -> None:
  metadata = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
  base = metadata["project"]["urls"]["Documentation"]
  pages = {
    "README.md": ("", "docs/chart.html"),
    "docs/index.md": ("", "docs/api.html", "docs/knowledge-reference.html"),
    "docs/api.md": ("docs/api.html",),
    "docs/knowledge-reference.md": ("docs/knowledge-reference.html",),
    "docs/contributing.md": ("",),
  }
  for document, targets in pages.items():
    tokens = MarkdownIt().parse((root / document).read_text(encoding="utf-8"))
    links = {
      child.attrGet("href")
      for token in tokens
      for child in token.children or ()
      if child.type == "link_open"
    }
    if not {base + target for target in targets} <= links:
      raise ValueError("Missing development documentation link in " + document)


@pytest.mark.parametrize(
  "document",
  [
    "pyproject.toml",
    "README.md",
    "docs/index.md",
    "docs/api.md",
    "docs/knowledge-reference.md",
    "docs/contributing.md",
  ],
)
def test_document_link_check_rejects_an_inconsistent_site_root(
  tmp_path: Path, document: str
) -> None:
  shutil.copytree(check.ROOT / "docs", tmp_path / "docs")
  for name in ("pyproject.toml", "README.md"):
    shutil.copyfile(check.ROOT / name, tmp_path / name)
  _check_development_document_links(tmp_path)
  metadata = tomllib.loads((tmp_path / "pyproject.toml").read_text(encoding="utf-8"))
  base = metadata["project"]["urls"]["Documentation"]
  page = tmp_path / document
  original = page.read_text(encoding="utf-8")
  assert base in original
  page.write_text(original.replace(base, "https://example.invalid/"), encoding="utf-8")
  with pytest.raises(ValueError, match="Missing development documentation link"):
    _check_development_document_links(tmp_path)


@pytest.mark.parametrize("mode", [(), ("-O",)])
def test_calendar_cleanup_fixture_is_opt_in_and_cleans_after_each_test(
  tmp_path: Path,
  mode: tuple[str, ...],
) -> None:
  """加载真实共享fixture：选用模块清理，未选用模块保留导入哨兵。"""
  source = Path(__file__).with_name("conftest.py")
  (tmp_path / "conftest.py").write_text(
    "from importlib.util import spec_from_file_location, module_from_spec\n"
    f"spec = spec_from_file_location('production_conftest', {str(source)!r})\n"
    "module = module_from_spec(spec)\nspec.loader.exec_module(module)\n"
    "unload_celestial = module.unload_celestial\n",
    encoding="utf-8",
  )
  for selected in (True, False):
    label = "selected" if selected else "unselected"
    marker = 'pytestmark = pytest.mark.usefixtures("unload_celestial")' if selected else ""
    comparison = "not in" if selected else "in"
    (tmp_path / f"test_{label}.py").write_text(
      "import sys\nfrom types import ModuleType\nimport pytest\n"
      f"{marker}\n"
      "def test_a_install_sentinel():\n"
      "  sys.modules['celestial_calendar.scope_probe'] = ModuleType('celestial_calendar.scope_probe')\n"
      "def test_b_observe_teardown_scope():\n"
      f"  assert 'celestial_calendar.scope_probe' {comparison} sys.modules\n",
      encoding="utf-8",
    )
  result = subprocess.run(
    (
      sys.executable,
      *mode,
      "-B",
      "-I",
      "-m",
      "pytest",
      "--confcutdir",
      str(tmp_path),
      "-p",
      "no:cacheprovider",
      "-q",
      str(tmp_path),
    ),
    cwd=tmp_path,
    env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
    capture_output=True,
    text=True,
    check=False,
  )
  assert result.returncode == 0, result.stdout + result.stderr
  assert "4 passed" in result.stdout


@pytest.fixture
def docs(tmp_path: Path) -> Path:
  (tmp_path / "docs").mkdir()
  (tmp_path / "docs/index.md").write_text("# 入口\n", encoding="utf-8")
  (tmp_path / "README.md").write_text("[指南](docs/index.md)\n", encoding="utf-8")
  return tmp_path


def source_tree(root: Path) -> Path:
  for name in SOURCE:
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_bytes(f"{name}\n".encode())
  (root / "LICENSE").write_bytes(b"license\n")
  return root


def build_sdist(
  path: Path,
  root: Path,
  changes: dict[str, bytes | None] | None = None,
  base: str | None = None,
) -> Path:
  return artifact_builders.build_sdist(path, root, SOURCE, "0.0.0", changes, base)


def build_wheel(
  path: Path,
  root: Path,
  changes: dict[str, bytes | None] | None = None,
  metadata: str | None = None,
) -> Path:
  return artifact_builders.build_wheel(path, root, "0.0.0", changes, metadata)


SITE = "https://example.test/site/"


def built_site(
  tmp_path: Path, api: str, readme_fragment: str, guide_fragment: str = "sec1"
) -> tuple[Path, Path]:
  root = tmp_path / "root"
  root.mkdir()
  (root / "pyproject.toml").write_text(
    f'[project.urls]\nDocumentation = "{SITE}"\n', encoding="utf-8"
  )
  (root / "README.md").write_text(
    f"[入口]({SITE}docs/api.html#chinese-domain-api)与[归月]({SITE}docs/stars.html#{readme_fragment})\n",
    encoding="utf-8",
  )
  html = tmp_path / "html"
  (html / "docs").mkdir(parents=True)
  (html / "docs/api.html").write_text(api, encoding="utf-8")
  (html / "docs/stars.html").write_text(
    '<section id="sec8"><span id="month-star-policy"></span><h2>归月与失败边界</h2>'
    '<span class="target" id="index-0"></span><dt id="ziwei.stars.month_star"></dt></section>',
    encoding="utf-8",
  )
  (html / "docs/liunian.html").write_text(
    f'<a class="reference internal" href="api.html#{guide_fragment}">'
    '<span class="std std-ref">API</span></a>'
    '<a class="reference internal" href="api.html#id1">'
    '<code class="xref py"><span class="pre">f</span></code></a>',
    encoding="utf-8",
  )
  return html, root


API_PAGE = (
  '<section id="sec1"><span id="chinese-domain-api"></span><h2>中文领域入口</h2></section>'
  '<dt id="id1"></dt>'
)


def test_html_targets_accept_unique_ids_and_links_to_section_headings(tmp_path: Path) -> None:
  check.check_html_targets(*built_site(tmp_path, API_PAGE, "month-star-policy"))


def test_html_targets_reject_a_repeated_id(tmp_path: Path) -> None:
  api = API_PAGE.replace('id="sec1"', 'id="id1"')
  with pytest.raises(ValueError, match=r"Duplicate HTML ids in docs/api\.html: id1"):
    check.check_html_targets(*built_site(tmp_path, api, "month-star-policy"))


@pytest.mark.parametrize(
  "fragment", ["归月与失败边界", "%E5%BD%92%E6%9C%88", "sec9", "index-0", "ziwei.stars.month_star"]
)
def test_html_targets_reject_a_readme_fragment_off_a_section_heading(
  tmp_path: Path, fragment: str
) -> None:
  with pytest.raises(ValueError, match="README link does not land on a section heading"):
    check.check_html_targets(*built_site(tmp_path, API_PAGE, fragment))


@pytest.mark.parametrize("fragment", ["id1", "sec9"])
def test_html_targets_reject_a_guide_section_link_off_a_section_heading(
  tmp_path: Path, fragment: str
) -> None:
  message = (
    f"Section link in docs/liunian.html does not land on a section heading: api.html#{fragment}"
  )
  with pytest.raises(ValueError, match=re.escape(message)):
    check.check_html_targets(*built_site(tmp_path, API_PAGE, "month-star-policy", fragment))


def test_empty_document_tree(tmp_path: Path) -> None:
  with pytest.raises(ValueError, match="docs must contain pages"):
    check_documents(tmp_path)


def test_docs_without_pages(docs: Path) -> None:
  (docs / "docs/index.md").unlink()
  (docs / "README.md").write_text("text\n", encoding="utf-8")
  with pytest.raises(ValueError, match="docs must contain pages"):
    check_documents(docs)


@pytest.mark.parametrize(
  "link", ["[missing](lost.md)", "![image](lost.png)", "[ref][r]\n\n[r]: lost.md"]
)
def test_broken_local_link(docs: Path, link: str) -> None:
  (docs / "README.md").write_text(link, encoding="utf-8")
  with pytest.raises(ValueError, match="Broken local link"):
    check_documents(docs)


def test_links_resolve_from_the_linking_page(docs: Path) -> None:
  (docs / "docs/guide").mkdir()
  (docs / "docs/guide/other.md").write_text("text\n", encoding="utf-8")
  (docs / "docs/figure.png").write_bytes(b"")
  (docs / "LICENSE").write_text("MIT\n", encoding="utf-8")
  (docs / "a b.md").write_text("text\n", encoding="utf-8")
  (docs / "README.md").write_text(
    "[指南](docs/index.md) ![图](docs/figure.png) [许可](LICENSE) [file](a%20b.md)\n"
    "`[sample](absent.md)` [web](https://example.org/guide) [anchor](#index)\n",
    encoding="utf-8",
  )
  page = docs / "docs/guide/intro.md"
  page.write_text("[兄弟](other.md) [上级](../index.md) [根](../../README.md)\n", encoding="utf-8")
  check_documents(docs)
  page.write_text("[不在本目录](index.md)\n", encoding="utf-8")
  with pytest.raises(ValueError, match=r"intro\.md: index\.md"):
    check_documents(docs)


def test_missing_readme(docs: Path) -> None:
  (docs / "README.md").unlink()
  assert any("Missing document" in error for error in document_errors(docs))


@pytest.fixture
def sphinx_source(tmp_path: Path) -> Path:
  """隔离文档只提供输入；命令、严格参数和失败传播仍来自生产入口。"""
  source = tmp_path / "source"
  (source / "docs").mkdir(parents=True)
  (source / "docs/conf.py").write_text(
    'extensions = ["sphinx.ext.doctest"]\nmaster_doc = "index"\n', encoding="utf-8"
  )
  (source / "index.rst").write_text(
    "Production fixture\n==================\n\nproduction-fixture-marker\n\n"
    ".. doctest::\n\n   >>> 2 + 2\n   4\n",
    encoding="utf-8",
  )
  return source


@pytest.mark.parametrize(
  "fault, builder",
  [
    ("directive-warning", "html"),
    ("reference-warning", "html"),
    ("doctest-warning", "doctest"),
    ("doctest-failure", "doctest"),
  ],
)
def test_real_sphinx_entry_propagates_builder_failure(
  sphinx_source: Path,
  tmp_path: Path,
  monkeypatch: pytest.MonkeyPatch,
  fault: str,
  builder: str,
) -> None:
  page = sphinx_source / "index.rst"
  text = page.read_text(encoding="utf-8")
  if fault == "directive-warning":
    text += "\n.. unknown-production-directive::\n"
  elif fault == "reference-warning":
    text += "\n:py:class:`unknown_production_module.MissingType`\n"
  elif fault == "doctest-failure":
    text = text.replace("   4\n", "   5\n")
  else:
    config = sphinx_source / "docs/conf.py"
    config.write_text(
      config.read_text(encoding="utf-8")
      + """
from sphinx.util import logging
def warn_doctest(app):
  if app.builder.name == "doctest":
    logging.getLogger(__name__).warning("doctest-only-warning")
def setup(app):
  app.connect("builder-inited", warn_doctest)
""",
      encoding="utf-8",
    )
  page.write_text(text, encoding="utf-8")
  monkeypatch.setattr(check, "ROOT", sphinx_source)
  output = tmp_path / "output"
  with pytest.raises(subprocess.CalledProcessError) as caught:
    check.sphinx_report(output)
  assert caught.value.returncode == 1
  command = caught.value.cmd
  assert command[command.index("-b") + 1] == builder
  if builder == "doctest":
    assert (output / "html/index.html").is_file()
    if fault == "doctest-failure":
      assert "1 failure" in (output / "doctest/output.txt").read_text(encoding="utf-8")
  else:
    assert not (output / "doctest").exists()


@pytest.fixture
def example_report() -> str:
  return "".join(
    f"Document: {document}\n2 tests in 1 item.\n"
    for document in ("README", "docs/chart", "docs/contributing")
  )


@pytest.mark.parametrize(
  "old, new",
  [
    ("item.", "item."),
    ("item.", "items."),
    (
      "2 tests in 1 item.\n",
      "1 item passed all tests:\n   2 tests in Document: group\n2 tests in 1 item.\n",
    ),
  ],
  ids=["item", "items", "document-word-in-group"],
)
def test_executed_examples(example_report: str, old: str, new: str) -> None:
  check_examples(example_report.replace(old, new))


@pytest.mark.parametrize("document", ["README", "docs/chart", "docs/contributing"])
@pytest.mark.parametrize("defect", ["missing", "zero"])
def test_each_document_needs_its_own_executed_examples(
  example_report: str, document: str, defect: str
) -> None:
  original = f"Document: {document}\n2 tests in 1 item.\n"
  changed = "" if defect == "missing" else f"Document: {document}\n0 tests in 1 item.\n"
  report = example_report.replace(original, changed)
  report += "Document: docs/index\n3 tests in 1 item.\n"
  with pytest.raises(ValueError, match=document):
    check_examples(report)


@pytest.fixture
def checked_docs_source(sphinx_source: Path) -> Path:
  root = check.ROOT
  shutil.copytree(
    root / "tools", sphinx_source / "tools", ignore=shutil.ignore_patterns("__pycache__")
  )
  for name in ("conf.py", "python-stdlib.inv"):
    shutil.copyfile(root / "docs" / name, sphinx_source / "docs" / name)
  shutil.copyfile(root / "pyproject.toml", sphinx_source / "pyproject.toml")
  shutil.copytree(root / "docs/_static", sphinx_source / "docs/_static")
  (sphinx_source / "index.rst").unlink()
  (sphinx_source / "docs/index.rst").write_text(
    "入口\n====\n\n.. toctree::\n\n   ../README\n   chart\n   contributing\n"
    "   api\n   knowledge-reference\n",
    encoding="utf-8",
  )
  (sphinx_source / "README.md").write_text(
    "# 入口示例\n\n```{doctest}\n>>> 2 + 2\n4\n```\n", encoding="utf-8"
  )
  for name in ("chart", "contributing"):
    (sphinx_source / "docs" / f"{name}.rst").write_text(
      f"{name}\n{'=' * len(name)}\n\n.. doctest::\n\n   >>> 2 + 2\n   4\n",
      encoding="utf-8",
    )
  source = sphinx_source / "src/ziwei"
  source.mkdir(parents=True)
  (source / "calendar.py").write_text("def celestial_version():\n  pass\n", encoding="utf-8")
  (sphinx_source / "docs/api.rst").write_text(
    "API\n===\n\n.. autofunction:: ziwei.calendar.celestial_version\n", encoding="utf-8"
  )
  (sphinx_source / "docs/knowledge-reference.md").write_text("# 知识参考\n", encoding="utf-8")
  return sphinx_source


def test_docs_command_exports_a_project_site(checked_docs_source: Path) -> None:
  result = subprocess.run(
    (sys.executable, "tools/check.py", "--docs-dir", "site"),
    cwd=checked_docs_source,
    capture_output=True,
    text=True,
    check=False,
  )
  assert result.returncode == 0, result.stdout + result.stderr
  assert "Documentation checks passed." in result.stdout
  site = checked_docs_source / "site"
  landing = (site / "html/index.html").read_text(encoding="utf-8")
  assert 'content="0; url=docs/index.html"' in landing
  assert 'href="docs/index.html"' in landing
  assert (site / "html/docs/index.html").is_file()
  check.check_api_reference(site / "html", checked_docs_source)
  check_knowledge_reference(site / "html")
  check_examples((site / "doctest/output.txt").read_text(encoding="utf-8"))
  assert (site / ".doctrees/html/environment.pickle").is_file()
  assert not list((site / "html").rglob("*.pickle"))
  assert not list((site / "html").rglob("*.doctree"))
  assert not (site / "artifacts").exists()
  assert not (site / "consumer").exists()
  commands = [line for line in result.stdout.splitlines() if line.startswith("+ ")]
  assert len(commands) == 2
  assert all(" -m sphinx " in command for command in commands)


@pytest.mark.parametrize("document, suffix", [("api", "rst"), ("knowledge-reference", "md")])
def test_docs_command_rejects_a_site_without_a_checked_page(
  checked_docs_source: Path, document: str, suffix: str
) -> None:
  index = checked_docs_source / "docs/index.rst"
  index.write_text(index.read_text(encoding="utf-8") + "   retained\n", encoding="utf-8")
  (checked_docs_source / "docs/retained.md").write_text("# 保留的指南\n", encoding="utf-8")
  (checked_docs_source / "docs" / f"{document}.{suffix}").unlink()
  text = index.read_text(encoding="utf-8")
  assert text.count(f"   {document}\n") == 1
  index.write_text(text.replace(f"   {document}\n", ""), encoding="utf-8")
  result = subprocess.run(
    (sys.executable, "tools/check.py", "--docs-dir", "site"),
    cwd=checked_docs_source,
    capture_output=True,
    text=True,
    check=False,
  )
  assert result.returncode == 1, result.stdout + result.stderr
  assert result.stdout.count("build succeeded.") == 2
  assert "FileNotFoundError" in result.stderr and f"{document}.html" in result.stderr
  assert not (checked_docs_source / "site/html/docs" / f"{document}.html").exists()


@pytest.mark.parametrize("member", ["file", ".retained", "nested"])
def test_docs_command_refuses_existing_output_without_changing_it(
  checked_docs_source: Path, member: str
) -> None:
  site = checked_docs_source / "site"
  if member == "file":
    site.write_bytes(b"retained output")
  else:
    site.mkdir()
    if member == "nested":
      (site / member).mkdir()
    else:
      (site / member).write_bytes(b"retained output")
  result = subprocess.run(
    (sys.executable, "tools/check.py", "--docs-dir", "site"),
    cwd=checked_docs_source,
    capture_output=True,
    text=True,
    check=False,
  )
  assert result.returncode == 1, result.stdout + result.stderr
  assert "Documentation output must be an empty directory" in result.stderr
  assert not any(line.startswith("+ ") for line in result.stdout.splitlines())
  if member == "file":
    assert site.read_bytes() == b"retained output"
  else:
    assert {path.name for path in site.iterdir()} == {member}
    if member == "nested":
      assert not list((site / member).iterdir())
    else:
      assert (site / member).read_bytes() == b"retained output"


@pytest.mark.parametrize(
  "fault, message",
  [
    ("entry", "Missing documentation entry point: docs/index.html"),
    ("html-warning", "Unknown directive type"),
  ],
)
def test_docs_command_rejects_invalid_exports(
  checked_docs_source: Path, fault: str, message: str
) -> None:
  if fault == "entry":
    (checked_docs_source / "docs/index.rst").rename(checked_docs_source / "docs/home.rst")
    with (checked_docs_source / "docs/conf.py").open("a", encoding="utf-8") as stream:
      stream.write('\nroot_doc = "docs/home"\n')
  else:
    with (checked_docs_source / "docs/api.rst").open("a", encoding="utf-8") as stream:
      stream.write("\n.. unknown-production-directive::\n")
  result = subprocess.run(
    (sys.executable, "tools/check.py", "--docs-dir", "site"),
    cwd=checked_docs_source,
    capture_output=True,
    text=True,
    check=False,
  )
  assert result.returncode == 1, result.stdout + result.stderr
  assert message in result.stdout + result.stderr
  assert "Documentation checks passed." not in result.stdout
  assert not (checked_docs_source / "site/html/index.html").exists()


@pytest.mark.parametrize("option", ["--artifacts-dir", "--doushu-artifacts-dir"])
def test_docs_and_artifact_commands_are_mutually_exclusive(tmp_path: Path, option: str) -> None:
  result = subprocess.run(
    (
      sys.executable,
      str(check.ROOT / "tools/check.py"),
      "--docs-dir",
      str(tmp_path / "site"),
      option,
      str(tmp_path / "artifacts"),
    ),
    cwd=tmp_path,
    capture_output=True,
    text=True,
    check=False,
  )
  assert result.returncode == 2
  assert "not allowed with argument" in result.stderr
  assert "Traceback" not in result.stderr
  assert not (tmp_path / "site").exists()
  assert not (tmp_path / "artifacts").exists()
  with pytest.raises(ValueError, match="mutually exclusive"):
    check.main(docs_dir=tmp_path / "site", artifacts_dir=tmp_path / "artifacts")
  with pytest.raises(ValueError, match="mutually exclusive"):
    check.main(docs_dir=tmp_path / "site", doushu_artifacts_dir=tmp_path / "artifacts")


def test_source_members_follow_the_tree(tmp_path: Path) -> None:
  for path in (
    "pyproject.toml",
    "src/ziwei/__init__.py",
    "src/ziwei/py.typed",
    "src/ziwei/stars/main.py",
    "tools/check.py",
    "tools/helper.sh",
    "tests/test_a.py",
    "tests/unit/test_nested.py",
    "docs/conf.py",
    "docs/python-stdlib.inv",
    "docs/_static/layout.css",
    "docs/index.md",
    "docs/guide/page.md",
    "docs/notes.txt",
    ".github/workflows/checks.yml",
    ".github/workflows/release.yml",
    ".github/workflows/extra.yaml",
    ".github/workflows/extra.yml",
  ):
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / path).touch()
  members = source_members(tmp_path)
  assert members == tuple(sorted(members))
  assert {
    "uv.lock",
    "src/ziwei/stars/main.py",
    "docs/guide/page.md",
    "docs/python-stdlib.inv",
    "docs/_static/layout.css",
    "tests/test_a.py",
    "tests/unit/test_nested.py",
    ".github/workflows/checks.yml",
    ".github/workflows/release.yml",
    ".github/workflows/extra.yaml",
    ".github/workflows/extra.yml",
  } <= set(members)
  assert {"tools/helper.sh", "docs/notes.txt"}.isdisjoint(members)


def test_sdist_of_the_tested_tree_passes(tmp_path: Path) -> None:
  root = source_tree(tmp_path / "root")
  check_sdist(build_sdist(tmp_path / "ziwei-0.0.0.tar.gz", root), "0.0.0", SOURCE, root)


@pytest.mark.parametrize("missing", [*SOURCE, "src/ziwei.egg-info/requires.txt"])
def test_incomplete_sdist(tmp_path: Path, missing: str) -> None:
  root = source_tree(tmp_path / "root")
  sdist = build_sdist(tmp_path / "ziwei-0.0.0.tar.gz", root, {missing: None})
  with pytest.raises(ValueError, match=f"missing: .*{re.escape(missing)}"):
    check_sdist(sdist, "0.0.0", SOURCE, root)


@pytest.mark.parametrize(
  "extra", ["src/ziwei/extra.py", ".review/notes.md", "@other/.review/note", "@.review/notes.md"]
)
def test_sdist_with_an_extra_file_is_rejected(tmp_path: Path, extra: str) -> None:
  root = source_tree(tmp_path / "root")
  sdist = build_sdist(tmp_path / "ziwei-0.0.0.tar.gz", root, {extra: b"x"})
  with pytest.raises(ValueError, match="unexpected files"):
    check_sdist(sdist, "0.0.0", SOURCE, root)


@pytest.mark.parametrize("changed", ["src/ziwei/__init__.py", "tools/check.py"])
def test_sdist_with_changed_bytes_is_rejected(tmp_path: Path, changed: str) -> None:
  root = source_tree(tmp_path / "root")
  sdist = build_sdist(tmp_path / "ziwei-0.0.0.tar.gz", root, {changed: b"changed\n"})
  with pytest.raises(ValueError, match=f"differs from the tested source: {re.escape(changed)}"):
    check_sdist(sdist, "0.0.0", SOURCE, root)


def test_sdist_with_a_link_is_rejected(tmp_path: Path) -> None:
  root = source_tree(tmp_path / "root")
  sdist = build_sdist(tmp_path / "ziwei-0.0.0.tar.gz", root)
  with tarfile.open(sdist) as archive:
    members = [(member, archive.extractfile(member)) for member in archive.getmembers()]
    contents = [(member, None if stream is None else stream.read()) for member, stream in members]
  with tarfile.open(sdist, "w:gz") as archive:
    for member, data in contents:
      archive.addfile(member, None if data is None else io.BytesIO(data))
    link = tarfile.TarInfo("ziwei-0.0.0/link")
    link.type = tarfile.SYMTYPE
    link.linkname = "/etc/passwd"
    archive.addfile(link)
  with pytest.raises(ValueError, match="only contain files and directories"):
    check_sdist(sdist, "0.0.0", SOURCE, root)


@pytest.mark.parametrize("name, version", [("ziwei", "9.0.0"), ("other", "0.0.0")])
def test_wrong_sdist_identity(tmp_path: Path, name: str, version: str) -> None:
  root = source_tree(tmp_path / "root")
  pkg_info = f"Name: {name}\nVersion: {version}\n".encode()
  sdist = build_sdist(tmp_path / "ziwei-0.0.0.tar.gz", root, {"PKG-INFO": pkg_info})
  with pytest.raises(ValueError, match="identity"):
    check_sdist(sdist, "0.0.0", SOURCE, root)


@pytest.mark.parametrize("base, with_metadata", [("ziwei-9.0.0", True), ("ziwei-0.0.0", False)])
def test_sdist_without_versioned_metadata(tmp_path: Path, base: str, with_metadata: bool) -> None:
  root = source_tree(tmp_path / "root")
  changes: dict[str, bytes | None] = {} if with_metadata else {"PKG-INFO": None}
  sdist = build_sdist(tmp_path / "ziwei-0.0.0.tar.gz", root, changes, base)
  with pytest.raises(ValueError, match="PKG-INFO"):
    check_sdist(sdist, "0.0.0", SOURCE, root)


def test_wheel_of_the_tested_tree_passes(tmp_path: Path) -> None:
  root = source_tree(tmp_path / "root")
  check_wheel(build_wheel(tmp_path / "test.whl", root), "0.0.0", root)


@pytest.mark.parametrize(
  "missing",
  ["ziwei/__init__.py", "ziwei/py.typed", "ziwei-0.0.0.dist-info/licenses/LICENSE"],
)
def test_incomplete_wheel(tmp_path: Path, missing: str) -> None:
  root = source_tree(tmp_path / "root")
  wheel = build_wheel(tmp_path / "test.whl", root, {missing: None})
  with pytest.raises(ValueError, match=f"missing: .*{re.escape(missing)}"):
    check_wheel(wheel, "0.0.0", root)


@pytest.mark.parametrize("extra", ["ziwei/extra.py", "ziwei-0.0.0.dist-info/extra.txt"])
def test_wheel_with_an_extra_file_is_rejected(tmp_path: Path, extra: str) -> None:
  root = source_tree(tmp_path / "root")
  wheel = build_wheel(tmp_path / "test.whl", root, {extra: b"x"})
  with pytest.raises(ValueError, match="unexpected files"):
    check_wheel(wheel, "0.0.0", root)


@pytest.mark.parametrize("changed", ["ziwei/__init__.py", "ziwei-0.0.0.dist-info/licenses/LICENSE"])
def test_wheel_with_changed_bytes_is_rejected(tmp_path: Path, changed: str) -> None:
  root = source_tree(tmp_path / "root")
  wheel = build_wheel(tmp_path / "test.whl", root, {changed: b"changed\n"})
  with pytest.raises(ValueError, match="differs from the tested source"):
    check_wheel(wheel, "0.0.0", root)


@pytest.mark.parametrize(
  ("old", "new", "message"),
  [
    (b"sha256=", b"sha256=A", "RECORD digest"),
    (b"RECORD,,", b"RECORD,sha256=A,1", "must not hash itself"),
  ],
)
def test_wheel_with_a_wrong_record_row_is_rejected(
  tmp_path: Path, old: bytes, new: bytes, message: str
) -> None:
  root = source_tree(tmp_path / "root")
  wheel = build_wheel(tmp_path / "test.whl", root)
  with ZipFile(wheel) as archive:
    contents = {name: archive.read(name) for name in archive.namelist()}
  record = "ziwei-0.0.0.dist-info/RECORD"
  contents[record] = contents[record].replace(old, new, 1)
  with ZipFile(wheel, "w") as archive:
    for name, data in contents.items():
      archive.writestr(name, data)
  with pytest.raises(ValueError, match=message):
    check_wheel(wheel, "0.0.0", root)


@pytest.mark.parametrize("name, version", [("ziwei", "9.0.0"), ("other", "0.0.0")])
def test_wrong_wheel_identity(tmp_path: Path, name: str, version: str) -> None:
  root = source_tree(tmp_path / "root")
  wheel = build_wheel(tmp_path / "test.whl", root, metadata=f"Name: {name}\nVersion: {version}\n")
  with pytest.raises(ValueError, match="identity"):
    check_wheel(wheel, "0.0.0", root)


def test_wheel_repeating_a_member_is_rejected(tmp_path: Path) -> None:
  root = source_tree(tmp_path / "root")
  wheel = build_wheel(tmp_path / "test.whl", root)
  with ZipFile(wheel, "a") as archive, pytest.warns(UserWarning, match="Duplicate"):
    archive.writestr("ziwei/py.typed", b"")
  with pytest.raises(ValueError, match="repeats a member"):
    check_wheel(wheel, "0.0.0", root)


def test_wheel_with_a_changed_knowledge_statement_is_rejected(tmp_path: Path) -> None:
  """在真实源码上改坏天刑解释的陈述并重算RECORD，制品检查须拒绝。"""
  root = Path(__file__).resolve().parents[1]
  check_wheel(build_wheel(tmp_path / "base.whl", root), "0.0.0", root)
  entry = load_catalog().get("entry.interpretation.tianxing-nature")
  assert isinstance(entry, KnowledgeEntry)
  data = (root / "src/ziwei/knowledge/data.py").read_bytes()
  statement = entry.statement.encode()
  assert data.count(statement) == 1
  changed = data.replace(statement, statement[:-3] + "吉".encode())
  wheel = build_wheel(tmp_path / "test.whl", root, {"ziwei/knowledge/data.py": changed})
  with pytest.raises(ValueError, match=r"differs from the tested source: ziwei/knowledge/data\.py"):
    check_wheel(wheel, "0.0.0", root)


@pytest.mark.parametrize(
  "names, pair",
  [
    (
      ("ziwei-0.0.0-py3-none-any.whl", "ziwei-0.0.0.tar.gz"),
      ("ziwei-0.0.0.tar.gz", "ziwei-0.0.0-py3-none-any.whl"),
    ),
    ((), None),
    (("a.whl",), None),
    (("a.tar.gz",), None),
    (("a.whl", "b.whl", "a.tar.gz"), None),
    (("a.tar.gz", "b.tar.gz", "a.whl"), None),
  ],
)
def test_built_artifacts_require_one_pair(
  tmp_path: Path, names: tuple[str, ...], pair: tuple[str, str] | None
) -> None:
  for name in names:
    (tmp_path / name).touch()
  if pair is None:
    with pytest.raises(ValueError, match="one sdist and one wheel"):
      built_artifacts(tmp_path)
  else:
    assert built_artifacts(tmp_path) == (tmp_path / pair[0], tmp_path / pair[1])


def test_distribution_dispatches_both_isolated_modes_outside_repository(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  calls: list[tuple[tuple[str, ...], Path]] = []
  source = tmp_path / "source"
  source.mkdir()
  (source / "pyproject.toml").write_bytes((check.ROOT / "pyproject.toml").read_bytes())
  monkeypatch.setattr(check, "ROOT", source)
  artifacts = tmp_path / "artifacts"
  artifacts.mkdir()
  sdist, wheel = artifacts / "ziwei.tar.gz", artifacts / "ziwei.whl"
  sdist.write_bytes(b"source")
  wheel.write_bytes(b"wheel")

  def fake_run(command: Sequence[str], *, cwd: Path = check.ROOT) -> None:
    calls.append((tuple(command), cwd))

  monkeypatch.setattr(check, "run", fake_run)
  monkeypatch.setattr(consumption, "run", fake_run)
  monkeypatch.setattr(check, "built_artifacts", lambda path: (sdist, wheel))
  monkeypatch.setattr(check, "source_members", lambda path: ())
  monkeypatch.setattr(check, "check_sdist", lambda *args: None)
  monkeypatch.setattr(check, "check_wheel", lambda *args: None)
  monkeypatch.setattr(check, "alias_from_sdist", lambda *args: wheel)
  monkeypatch.setattr(check, "consume_alias", lambda *args, **kwargs: None)
  typing_calls: list[Path] = []
  monkeypatch.setattr(check, "check_alias_typing", lambda directory: typing_calls.append(directory))
  check.check_distribution(tmp_path)
  assert typing_calls == [tmp_path]
  python = (
    tmp_path / "consumer" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
  )
  script = str(check.ROOT / "tools/installed_check.py")
  version = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))["project"][
    "version"
  ]
  assert calls[6:8] == [
    ((str(python), "-I", script, version), tmp_path),
    ((str(python), "-O", "-I", script, version), tmp_path),
  ]
  fixtures = source / "tests/fixtures"
  assert calls[8:] == [
    (
      (
        str(python),
        *mode,
        "-I",
        str(fixtures / "result_isolation.py"),
        str(fixtures / name),
        "ziwei",
        "--installed",
      ),
      tmp_path,
    )
    for mode in ((), ("-O",))
    for name in ("result-lunar.json", "result-civil.json")
  ]
  assert str(wheel) in calls[5][0]
  assert "--no-deps" in calls[5][0]
  assert "--no-isolation" in calls[0][0]
  assert calls[1] == ((sys.executable, "-m", "twine", "check", str(sdist), str(wheel)), source)
  assert calls[2] == (
    (
      "uv",
      "export",
      "--locked",
      "--no-dev",
      "--no-emit-project",
      "--no-editable",
      "--output-file",
      str(tmp_path / "runtime.txt"),
    ),
    source,
  )
  assert calls[4] == (
    (
      "uv",
      "pip",
      "install",
      "--python",
      str(python),
      "--require-hashes",
      "--default-index",
      "https://pypi.org/simple",
      "--requirements",
      str(tmp_path / "runtime.txt"),
    ),
    source,
  )


def test_build_backend_is_explicitly_in_the_locked_development_group() -> None:
  metadata = tomllib.loads((check.ROOT / "pyproject.toml").read_text(encoding="utf-8"))
  assert set(metadata["build-system"]["requires"]) <= set(metadata["dependency-groups"]["dev"])


def test_current_installed_metadata_matches_the_project() -> None:
  project = tomllib.loads((check.ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
  installed = distribution("ziwei")
  assert installed.metadata["Name"] == project["name"] == "ziwei"
  assert installed.version == project["version"]
  assert SpecifierSet(installed.metadata["Requires-Python"]) == SpecifierSet(
    project["requires-python"]
  )
  assert set(installed.requires or ()) == set(project["dependencies"])
  assert set(installed.metadata.get_all("Classifier") or ()) == set(project["classifiers"])
  assert set(installed.metadata.get_all("Project-URL") or ()) == {
    f"{name}, {url}" for name, url in project["urls"].items()
  }


def test_retained_artifacts_preserve_the_pre_consumption_bytes(tmp_path: Path) -> None:
  files = (tmp_path / "a.tar.gz", tmp_path / "a.whl")
  for path in files:
    path.write_bytes(path.name.encode())
  hashes = {path: artifacts.file_sha256(path) for path in reversed(files)}
  kept = tmp_path / "kept"
  artifacts.preserve_artifacts(hashes, kept)
  for path, digest in hashes.items():
    assert artifacts.file_sha256(kept / "packages" / path.name) == digest
  assert (kept / "SHA256SUMS").read_bytes() == "".join(
    f"{hashes[path]}  {path.name}\n" for path in files
  ).encode()
  with pytest.raises(ValueError, match="empty directory"):
    artifacts.preserve_artifacts(hashes, kept)


def test_retaining_an_already_changed_file_fails(tmp_path: Path) -> None:
  sdist = tmp_path / "a.tar.gz"
  sdist.write_bytes(b"source")
  path = tmp_path / "a.whl"
  path.write_bytes(b"original")
  original = artifacts.file_sha256(path)
  path.write_bytes(b"changed")
  with pytest.raises(ValueError, match="changed during"):
    artifacts.preserve_artifacts(
      {sdist: artifacts.file_sha256(sdist), path: original}, tmp_path / "kept"
    )
  assert not (tmp_path / "kept/SHA256SUMS").exists()


def test_copy_corruption_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  files = tmp_path / "a.tar.gz", tmp_path / "a.whl"
  for path in files:
    path.write_bytes(b"original")
  hashes = {path: artifacts.file_sha256(path) for path in files}
  monkeypatch.setattr(shutil, "copyfile", lambda src, dst: dst.write_bytes(b"corrupt"))
  with pytest.raises(ValueError, match="Artifact copy differs"):
    artifacts.preserve_artifacts(hashes, tmp_path / "kept")
  assert not (tmp_path / "kept/SHA256SUMS").exists()


@pytest.mark.parametrize("defect", ["count", "name", "order", "uppercase", "crlf", "no-newline"])
def test_checksum_contract(tmp_path: Path, defect: str) -> None:
  names = "ziwei-0.1.0.tar.gz", "ziwei-0.1.0-py3-none-any.whl"
  hashes = "a" * 64, "b" * 64
  text = artifacts.checksum_text(names, hashes)
  path = tmp_path / "SHA256SUMS"
  path.write_bytes(text.encode())
  assert artifacts.read_checksums(path, names) == hashes
  match defect:
    case "count":
      text += "extra\n"
    case "name":
      text = text.replace(names[1], "other.whl")
    case "order":
      text = "\n".join(reversed(text.splitlines())) + "\n"
    case "uppercase":
      text = text.replace("a" * 64, "A" * 64)
    case "crlf":
      text = text.replace("\n", "\r\n")
    case "no-newline":
      text = text.rstrip("\n")
  path.write_bytes(text.encode())
  with pytest.raises(ValueError, match="build checksum"):
    artifacts.read_checksums(path, names)


def test_installed_consumption_refuses_a_repository_directory() -> None:
  with pytest.raises(ValueError, match="outside the repository"):
    consumption.install_and_consume(
      Path("a.whl"), "0.1.0", check.ROOT / "build/consumer", root=check.ROOT
    )


@pytest.mark.parametrize(
  "retain_primary, retain_alias", [(False, False), (True, False), (False, True), (True, True)]
)
def test_main_runs_every_gate_in_order(
  monkeypatch: pytest.MonkeyPatch, tmp_path: Path, retain_primary: bool, retain_alias: bool
) -> None:
  calls: list[object] = []

  def fake_run(command: Sequence[str], *, cwd: Path = check.ROOT) -> None:
    calls.append(tuple(command[1:]))

  def fake_report(directory: Path) -> str:
    calls.append("sphinx_report")
    (directory / "html/docs").mkdir(parents=True)
    (directory / "html/docs/index.html").touch()
    return "report"

  monkeypatch.setattr(check, "run", fake_run)
  monkeypatch.setattr(check, "check_documents", lambda root: calls.append("check_documents"))
  monkeypatch.setattr(check, "sphinx_report", fake_report)
  monkeypatch.setattr(check, "check_examples", lambda report: calls.append(("examples", report)))
  monkeypatch.setattr(
    check, "check_api_reference", lambda directory, root: calls.append("api_reference")
  )
  monkeypatch.setattr(
    check, "check_html_targets", lambda directory, root: calls.append("html_targets")
  )
  monkeypatch.setattr(
    check, "check_knowledge_reference", lambda directory: calls.append("knowledge_reference")
  )
  monkeypatch.setattr(
    check,
    "check_distribution",
    lambda directory, *, artifacts_dir=None, doushu_artifacts_dir=None: calls.append(
      ("distribution", artifacts_dir, doushu_artifacts_dir)
    ),
  )
  monkeypatch.setenv("SCRATCH", str(tmp_path))
  destination = tmp_path / "kept" if retain_primary else None
  alias_destination = tmp_path / "alias-kept" if retain_alias else None
  check.main(artifacts_dir=destination, doushu_artifacts_dir=alias_destination)
  assert calls == [
    ("-m", "ruff", "check", "."),
    ("-m", "ruff", "format", "--check", "."),
    ("-m", "mypy"),
    ("-m", "pytest", "--cov", "--cov-report=term-missing"),
    (
      "-O",
      "-m",
      "pytest",
      "-W",
      "ignore:assertions not in test modules or plugins:pytest.PytestConfigWarning",
    ),
    "check_documents",
    "sphinx_report",
    ("examples", "report"),
    "api_reference",
    "html_targets",
    "knowledge_reference",
    ("distribution", destination, alias_destination),
  ]


def test_main_stops_at_the_first_failure(monkeypatch: pytest.MonkeyPatch) -> None:
  calls: list[object] = []

  def fake_run(command: Sequence[str], *, cwd: Path = check.ROOT) -> None:
    calls.append(tuple(command[1:3]))
    if "mypy" in command:
      raise subprocess.CalledProcessError(1, command)

  monkeypatch.setattr(check, "run", fake_run)
  monkeypatch.setattr(check, "check_documents", lambda: calls.append("check_documents"))
  with pytest.raises(subprocess.CalledProcessError):
    check.main()
  assert calls[-1] == ("-m", "mypy")
  assert "check_documents" not in calls
