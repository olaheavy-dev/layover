# Project setting (not a template layer). The base Makefile includes mk/*.mk after it sets SHELL,
# so the last assignment wins. Remove this file once the template update that carries the same
# guard in its Makefile has landed (#339).
#
# GNU Make 3.81, which macOS ships, ignores .SHELLFLAGS: the GNU Make NEWS lists it as new in 3.82. So the
# template's `.SHELLFLAGS := -eu -o pipefail -c` never applies there, and a recipe keeps going after
# a failed command. On 3.81 the flags go into SHELL itself instead: Make runs `$(SHELL) -c <recipe>`.
# https://www.gnu.org/software/make/manual/html_node/Choosing-the-Shell.html (SHELL, .SHELLFLAGS)
# https://cgit.git.savannah.gnu.org/cgit/make.git/tree/NEWS (Version 3.82: "New special variable: .SHELLFLAGS")
ifneq ($(filter 3.81,$(MAKE_VERSION)),)
SHELL := bash -eu -o pipefail
endif
