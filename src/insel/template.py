import re
import tempfile
from pathlib import Path
from typing import Any

from .insel import Insel
from .temporary_model import TemporaryModel


class Template(TemporaryModel):
    """
    Allows to modify parameters inside an INSEL or Vseit model, run the model,
    and return the results. It can be convenient for parametric analyses.

    If template_path is an absolute path, the corresponding template will be used.
    If template_path is a relative path, the template will be searched in templates/ folder.

    Templates can either be .insel or .vseit files.
    If template_path has no extension, '.insel' will be appended by default.

    Parameters can either be:
        * INSEL C constants ("C XYZ 123")
        * Vseit constants ("Define global constant")
        * $ XYZ || 123 $ placeholders.

    Values can either be integers, floats, strings or lists.
    """

    # dirname is relative to current working directory.
    # NOTE: It should not be resolved yet, because CWD might change after "import insel"
    dirname: Path = Path("templates")
    # $ placeholder_example || 1.234 $
    placeholder_pattern = re.compile(
        r"\$([\w ]+)(?:\[(\d+)\] *)?(?:\|\|([\-\w \.\*]*))?\$"
    )
    # C constant_example 1.234
    constants_pattern = re.compile(
        r'^C\s+(\w+)\s+(["\+\-\w \.\']+)(?:% .*)?\n', re.MULTILINE
    )
    # Gnuplot script of PLOT, PLOTP, PLOTPMC and PLOTPM3D blocks: first string after "B n PLOT..." or "S n PLOT..."
    gnuplot_pattern = re.compile(
        r"(^[BS]\s+\d+\s+PLOT\w*\b(?:(?!^[BS]\s)[^'])*')([^']*)(?=')", re.MULTILINE | re.IGNORECASE
    )
    # Will be used to disable gnuplot
    empty_gnuplot = Path(tempfile.gettempdir()) / "empty.gnuplot"

    def __init__(self, template_path, delete_after=True, run_in_templates_folder=True, **parameters) -> None:
        super().__init__(delete_after)
        template_path = Path(template_path)
        if template_path.suffix == ".vseit":
            self.template_path: Path = template_path
        else:
            self.template_path: Path = template_path.with_suffix(".insel")
        self.name: str = self.template_path.stem
        self.parameters: dict[str, Any] = self.add_defaults_to(parameters)
        if run_in_templates_folder:
            self.temp_dir = self.template_full_path().parent
        else:
            self.temp_dir = None

    def template_full_path(self) -> Path:
        full_path: Path = Template.dirname.resolve() / self.template_path
        if full_path.exists():
            return full_path
        else:
            raise FileNotFoundError(f"No template in {full_path}")

    def replace_placeholders(self, match_object: re.Match) -> str:
        var_name: str
        index: str
        default: str
        var_name, index, default = match_object.groups()
        var_name = var_name.strip()
        if var_name in self.parameters:
            if index:
                try:
                    return str(self.parameters[var_name][int(index)])
                except TypeError as err:
                    raise AttributeError(f"'{var_name}' should be an array.") from err
            else:
                return str(self.parameters[var_name])
        elif default is not None:
            return default
        else:
            raise AttributeError(
                f"UndefinedValue for '{var_name}' in {self.name}.insel template"
            )

    def replace_constants(self, match_object: re.Match) -> str:
        var_name: str
        default: str
        var_name, default = match_object.groups()
        var_name = var_name.strip()
        value = repr(self.parameters[var_name]) if var_name in self.parameters else default
        return f"C {var_name} {value}\n"

    def disable_gnuplot(self, content) -> str:
        empty = Template.empty_gnuplot.as_posix()
        content, count = re.subn(Template.gnuplot_pattern, lambda match: match[1] + empty, content)
        if count:
            with open(Template.empty_gnuplot, "w", encoding="utf-8") as tmp_gnuplot:
                tmp_gnuplot.write("exit\n")
        return content

    def add_defaults_to(self, parameters):
        defaults = {
            "bp_folder": Insel.dirname / "data" / "bp",
            "data_folder": Template.dirname.parent / "data",
            "template_folder": Template.dirname,
            "gnuplot": False,
            "template_name": self.name,
        }
        defaults.update(parameters)
        return defaults

    def content(self) -> str:
        # Replace unknown chars with backslash + code, so that content can be fed to INSEL
        with open(
            self.template_full_path(), encoding="utf-8", errors="backslashreplace"
        ) as template:
            content = template.read()
            content = re.sub(
                Template.constants_pattern, self.replace_constants, content
            )
            content = re.sub(
                Template.placeholder_pattern, self.replace_placeholders, content
            )
            if not self.parameters["gnuplot"]:
                content = self.disable_gnuplot(content)
            # NOTE: Test if variable hasn't been used?
            return content

    def __str__(self):
        return self.name
