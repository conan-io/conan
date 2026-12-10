import os

import conan
from conan.api.output import cli_out_write
from conan.cli.command import conan_command, conan_subcommand
from conan.errors import ConanException
from conan.internal.util.files import load

_SKILL_FOLDER = os.path.join(os.path.dirname(conan.__file__), "skills", "conan")


@conan_command(group="Consumer")
def skill(conan_api, parser, *args):  # noqa
    """
    (Experimental) Show the Conan skill, the instructions for coding agents that use Conan.
    """


@conan_subcommand(formatters={"text": cli_out_write})
def skill_show(conan_api, parser, subparser, *args):  # noqa
    """
    Print the Conan skill in Markdown, or one of its references.
    """
    subparser.add_argument("reference", nargs="?",
                           help="Reference to print, as listed at the end of the skill")
    args = parser.parse_args(*args)

    references_folder = os.path.join(_SKILL_FOLDER, "references")
    references = sorted(f[:-3] for f in os.listdir(references_folder) if f.endswith(".md"))
    if args.reference is None:
        # Read this way, the agent has no references/ folder to open the links of SKILL.md
        lines = ["", "## Reading the references", "",
                 "You are reading this skill through `conan skill show`, so its `references/` "
                 "files are not on disk. Print them with:", ""]
        lines += [f"- `references/{r}.md`: `conan skill show {r}`" for r in references]
        return load(os.path.join(_SKILL_FOLDER, "SKILL.md")) + "\n".join(lines)

    # Also accept the path the SKILL.md links to, such as references/recipes.md
    name = os.path.basename(args.reference)
    name = name[:-3] if name.endswith(".md") else name
    if name not in references:
        raise ConanException(f"Unknown skill reference '{args.reference}'. "
                             f"Available: {', '.join(references)}")
    return load(os.path.join(references_folder, f"{name}.md"))
