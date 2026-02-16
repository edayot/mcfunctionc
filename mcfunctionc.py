
from dataclasses import dataclass, field
import os
from beet import Context
from mecha import AstCommand, AstMessage, AstNumber, Diagnostic, DiagnosticCollection, DiagnosticError, Mecha
from tokenstream import InvalidSyntax, set_location
import subprocess

ENTRYPOINT = "minecraft:_start"
mc = Mecha()

def normalise_key(key: str):
    return key.removeprefix("minecraft:").replace(":", "_")

@dataclass
class Asm:
    text_section: list[str] = field(default_factory=list)
    data_section: list[str] = field(default_factory=list)

    def generate_command(self, command: AstCommand):
        self.text_section.append(f"\t# COMMAND {mc.serialize(command)}")
        match command.identifier:
            case "return:value":
                value = command.arguments[0]
                assert isinstance(value, AstNumber)
                self.text_section.append(f"\tmovl $1, %eax")
                self.text_section.append(f"\tmovl ${value.value}, %ebx")
                self.text_section.append(f"\tint $0x80")
            case "say:message":
                value = command.arguments[0]
                assert isinstance(value, AstMessage)
                assert len(value.fragments) == 1
            case _:
                raise command.emit_error(InvalidSyntax(f"Unsupported indentifier {repr(command.identifier)}"))
        return self.text_section


    def generate_function(self, ctx: Context, func: str):
        self.text_section.append(f"# FUNCTION: {func}")
        self.text_section.append(f"{normalise_key(func)}:")

        source = ctx.data.functions[func]
        source_path = source.source_path
        try:
            ast = mc.parse(source, multiline=True)
            for command in ast.commands:
                self.generate_command(command)
        except InvalidSyntax as exc:
            d = Diagnostic(
                level="error",
                message=str(exc),
                notes=exc.notes,
                filename=str(source_path),
            )
            raise DiagnosticError(DiagnosticCollection([set_location(d, exc)])) from exc
            

    def get_asm(self, ctx: Context):
        self.text_section.append(".section .text")
        self.text_section.append(".globl _start")
        self.generate_function(ctx, ENTRYPOINT)

        return "\n".join(self.data_section) + "\n\n" + "\n".join(self.text_section) + "\n\n"


def beet_default(ctx: Context):
    asm = Asm()


    assert ENTRYPOINT in ctx.data.functions, f"You should define function at {ENTRYPOINT}"
    
    
    final = asm.get_asm(ctx)
    yield
    if ctx.output_directory:
        os.makedirs(ctx.output_directory, exist_ok=True)
        with open(ctx.output_directory / "main.s", "w") as f:
            f.write(final)
        subprocess.run([
            "as", 
            (ctx.output_directory / "main.s"), 
            "-o", (ctx.output_directory / "main.o"),
        ])
        subprocess.run([
            "ld",
            (ctx.output_directory / "main.o"),
            "-o", (ctx.output_directory / "main"),
        ])
    else:
        print(final)

    