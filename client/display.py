from rich.console import Console

console = Console()
APP_NAME = "Observer"
LOGO = """
 ###   ####    ####  #####  ####   #   #  #####  ####
#   #  #   #  #      #      #   #  #   #  #      #   #
#   #  ####    ###   ####   ####   #   #  ####   ####
#   #  #   #      #  #      #  #    # #   #      #  #
 ###   ####   ####   #####  #   #    #    #####  #   #
""".strip("\n")


def show_logo() -> None:
    if console.width >= max(map(len, LOGO.splitlines())):
        console.print(LOGO, style="bold cyan", highlight=False)
    console.print(APP_NAME, style="bold cyan")
