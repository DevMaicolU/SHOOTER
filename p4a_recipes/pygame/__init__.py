"""Receta local de python-for-android para compilar pygame 2.1.3 con Python 3.11 + NDK 25b."""

from __future__ import annotations

from os.path import join

from pythonforandroid.recipe import CompiledComponentsPythonRecipe
from pythonforandroid.toolchain import current_directory


class Pygame2Recipe(CompiledComponentsPythonRecipe):
    """Receta SDL2 para pygame 2.1.3 (compatible con Python 3.11 y Android NDK 25b)."""

    version = "2.1.3"
    url = "https://github.com/pygame/pygame/archive/{version}.tar.gz"

    site_packages_name = "pygame"
    name = "pygame"

    depends = ["sdl2", "sdl2_image", "sdl2_mixer", "sdl2_ttf", "setuptools", "jpeg", "png"]
    call_hostpython_via_targetpython = False
    install_in_hostpython = False

    def prebuild_arch(self, arch) -> None:
        super().prebuild_arch(arch)
        with current_directory(self.get_build_dir(arch.arch)):
            with open(join("buildconfig", "Setup.Android.SDL2.in"), encoding="utf-8") as fh:
                setup_template = fh.read()

            original = "surface src_c/surface.c"
            assert original in setup_template, "No se encontró la línea surface"
            setup_template = setup_template.replace(
                original,
                "surface src_c/simd_blitters_sse2.c src_c/simd_blitters_avx2.c src_c/surface.c",
            )

            env = self.get_recipe_env(arch)
            env["ANDROID_ROOT"] = join(self.ctx.ndk.sysroot, "usr")

            png = self.get_recipe("png", self.ctx)
            png_build = png.get_build_dir(arch.arch)
            png_lib_dir = join(png_build, ".libs")
            png_inc_dir = png_build

            jpeg = self.get_recipe("jpeg", self.ctx)
            jpeg_inc_dir = jpeg_lib_dir = jpeg.get_build_dir(arch.arch)

            sdl_mixer_includes = ""
            sdl2_mixer_recipe = self.get_recipe("sdl2_mixer", self.ctx)
            for include_dir in sdl2_mixer_recipe.get_include_dirs(arch):
                sdl_mixer_includes += f"-I{include_dir} "

            sdl2_image_includes = ""
            sdl2_image_recipe = self.get_recipe("sdl2_image", self.ctx)
            for include_dir in sdl2_image_recipe.get_include_dirs(arch):
                sdl2_image_includes += f"-I{include_dir} "

            setup_file = setup_template.format(
                sdl_includes=(
                    " -I" + join(self.ctx.bootstrap.build_dir, "jni", "SDL", "include")
                    + " -L" + join(self.ctx.bootstrap.build_dir, "libs", str(arch))
                    + " -L" + png_lib_dir
                    + " -L" + jpeg_lib_dir
                    + " -L" + arch.ndk_lib_dir_versioned
                ),
                sdl_ttf_includes="-I" + join(self.ctx.bootstrap.build_dir, "jni", "SDL2_ttf"),
                sdl_image_includes=sdl2_image_includes,
                sdl_mixer_includes=sdl_mixer_includes,
                jpeg_includes="-I" + jpeg_inc_dir,
                png_includes="-I" + png_inc_dir,
                freetype_includes="",
            )
            with open("Setup", "w", encoding="utf-8") as fh:
                fh.write(setup_file)

    def get_recipe_env(self, arch) -> dict[str, str]:
        env = super().get_recipe_env(arch)
        env["USE_SDL2"] = "1"
        env["PYGAME_CROSS_COMPILE"] = "TRUE"
        env["PYGAME_ANDROID"] = "TRUE"
        extra_flags = (
            " -Wno-error=incompatible-function-pointer-types"
            " -Wno-error=implicit-function-declaration"
        )
        env["CFLAGS"] = env.get("CFLAGS", "") + extra_flags
        return env


recipe = Pygame2Recipe()
