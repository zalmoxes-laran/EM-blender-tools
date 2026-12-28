# scripts/build.py
import os
import sys
import shutil
import subprocess
import zipfile
from pathlib import Path
from version_manager import VersionManager, target_for

def clean_build_directory(build_dir: Path):
    """Pulisce la directory di build completamente"""
    if build_dir.exists():
        print(f"Cleaning build directory: {build_dir}")
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True)
    print(f"✅ Build directory cleaned and recreated")

def copy_source_files(source_dir: Path, build_dir: Path):
    """Copia i file sorgente nella directory di build"""
    exclude_patterns = {
        '.git', '.github', '__pycache__', '*.pyc', 'build', 'dist',
        'scripts', '.gitignore', '.vscode', '.DS_Store', '*.blext',
        'blender_manifest_template.toml', 'version.json', 'em.bat', 'em.sh',
        '*.backup', 'lib',  # Escludi 'lib' (vecchio approccio) ma NON 'wheels'!

    }
    
    exclude_extensions = {'.blext', '.backup'}  # Escludi per estensione
    
    print(f"Copying source files from {source_dir} to {build_dir}")
    copied_files = 0
    skipped_files = 0
    
    for item in source_dir.iterdir():
        # Skip excluded patterns
        if item.name in exclude_patterns:
            print(f"  Skipping (excluded): {item.name}")
            skipped_files += 1
            continue
            
        # Skip by extension
        if item.suffix in exclude_extensions:
            print(f"  Skipping (extension): {item.name}")
            skipped_files += 1
            continue
            
        if item.name.startswith('.'):
            print(f"  Skipping (hidden): {item.name}")
            skipped_files += 1
            continue
            
        dest = build_dir / item.name
        if item.is_dir():
            # Skip certain directories entirely  
            if item.name in {'build', '__pycache__', '.git', '.github', 'lib'}:
                print(f"  Skipping directory: {item.name}")
                skipped_files += 1
                continue
            print(f"  Copying directory: {item.name}")
            shutil.copytree(item, dest, ignore=shutil.ignore_patterns(
                '__pycache__', '*.pyc', '*.blext', '.backup'))
        else:
            print(f"  Copying file: {item.name}")
            shutil.copy2(item, dest)
            copied_files += 1
    
    print(f"✅ Copied {copied_files} files and directories")
    print(f"⏭️  Skipped {skipped_files} excluded items")

def download_platform_wheels(platform: str, wheels_dir: Path, python_version: str = '3.11'):
    """Download wheels for specific platform"""
    # Platform mapping
    platform_map = {
        'windows': 'win_amd64',
        'macos-intel': 'macosx_10_13_x86_64',
        'macos-arm': 'macosx_11_0_arm64',
        'linux': 'manylinux2014_x86_64'
    }

    cp_tag = f"cp{python_version.replace('.', '')}"
    pip_platform = platform_map.get(platform, 'win_amd64')
    requirements_file = Path(__file__).parent / 'requirements_wheels.txt'

    print(f"Downloading wheels for {platform} ({pip_platform}) Python {python_version}...")

    with open(requirements_file, 'r') as f:
        packages = [line.strip() for line in f if line.strip() and not line.startswith('#')]

    for package in packages:
        cmd = [
            sys.executable, '-m', 'pip', 'download',
            package,
            '--only-binary=:all:',
            '--platform', pip_platform,
            '--python-version', python_version,
            '--implementation', 'cp',
            '--abi', cp_tag,
            '-d', str(wheels_dir)
        ]
        result = subprocess.run(cmd, capture_output=True)
        if result.returncode != 0:
            print(f"Warning: Failed to download {package} for {platform} (Python {python_version})")

def refresh_bundled_s3dgraphy(python_version: str = '3.11') -> None:
    """Rebuild the bundled s3dgraphy wheel from the sibling checkout, if it is there.

    A wheel is a COPY, and on 17 Aug 2026 the copy in `wheels/` was days older
    than the library while declaring the same version (`1.6.0.dev14` on both
    sides) — so the addon ran old code and the only symptom was an ImportError
    inside a button press. Building it here means a `.blext` cannot ship a
    s3dgraphy older than the source that was on the machine that built it.

    **Best-effort, and loud about it**: no sibling checkout (a build from a
    tarball, a CI runner with only this repo) leaves the existing wheel alone and
    says so. Refusing to build would turn a convenience into a requirement.
    """
    script = Path(__file__).parent / 'rebundle_s3dgraphy.py'
    source = Path(__file__).parent.parent.parent / 's3Dgraphy'
    if not script.is_file():
        return
    if not (source / 'pyproject.toml').is_file():
        print(f"ℹ️  no s3Dgraphy checkout at {source}: keeping the bundled wheel "
              f"as it is (run scripts/rebundle_s3dgraphy.py where the source is)")
        return
    # MICRO risorsa-file (1 Oct 2026) · when the source IS the pinned version,
    # the bundle is the PUBLISHED wheel of that version, byte for byte: that is
    # what `em.sh setup` installs for everybody else, and a wheel rebuilt here
    # from the "same" version measured different (a renamed module still in it).
    # Only a source that has moved past the pin (unpublished) is built.
    import re as _re
    pin = _re.search(r"^s3dgraphy(?:>=|==)([^,\s]+)",
                     (Path(__file__).parent / 'requirements_wheels.txt').read_text(),
                     _re.MULTILINE)
    here = _re.search(r'^version\s*=\s*"([^"]+)"',
                      (source / 'pyproject.toml').read_text(), _re.MULTILINE)
    if pin and here and pin.group(1) == here.group(1):
        print(f"🔁 bundling the published s3dgraphy {pin.group(1)} (PyPI)…")
        argv = [sys.executable, str(script), '--pypi', pin.group(1),
                '--source', str(source)]
    else:
        print("🔁 rebuilding the bundled s3dgraphy wheel from source "
              f"({here.group(1) if here else '?'}, pin {pin.group(1) if pin else '?'})…")
        argv = [sys.executable, str(script), '--python', python_version,
                '--source', str(source)]
    result = subprocess.run(argv)
    if result.returncode != 0:
        # The script's own output already said what is stale or why pip failed.
        print("⚠️  the bundled s3dgraphy wheel is NOT aligned with the source — "
              "see above. Building anyway; fix it before publishing.")


def unreleased_suffix(root_dir: Path) -> str:
    """``-unreleased-<commit>`` (and ``-dirty`` with uncommitted tracked
    changes) for a dev build's FILE NAME.

    The version in the manifest is the last published one (a dev build does not
    bump it), so `em_tools-v1.6.0-dev.9.blext` built from later commits carried
    exactly the name of the published dev.9 — a file that is not that release,
    under its name. The suffix goes on the file only: the manifest version, the
    one Blender reads, is unchanged.
    """
    def git(*args):
        out = subprocess.run(['git', *args], cwd=root_dir, capture_output=True, text=True)
        return out.stdout.strip() if out.returncode == 0 else ""
    sha = git('rev-parse', '--short', 'HEAD') or "nogit"
    dirty = "-dirty" if git('status', '--porcelain', '--untracked-files=no') else ""
    return f"-unreleased-{sha}{dirty}"


def write_build_info(root_dir: Path, build_dir: Path) -> None:
    """``build_info.json`` in the package: the commit it was built from.

    VLONG-DEV27/D2 · the stamp born in Blender names the software that made a
    file with its COMMIT, not only its version (dtcstamp: «"EM Tools 1.6" does
    not say which build»). The installed add-on has no ``.git``; this file is
    how it knows (``birth_stamp.addon_commit``)."""
    import json
    def git(*args):
        out = subprocess.run(['git', *args], cwd=root_dir, capture_output=True, text=True)
        return out.stdout.strip() if out.returncode == 0 else ""
    info = {"commit": git('rev-parse', '--short', 'HEAD'),
            "dirty": bool(git('status', '--porcelain', '--untracked-files=no'))}
    (build_dir / "build_info.json").write_text(json.dumps(info) + "\n", encoding="utf-8")
    print(f"build_info.json: {info}")


def build_extension(mode: str = 'dev', platform: str = None, python_version: str = None):
    """Costruisce l'extension in modalità specificata.

    ``python_version`` None: the Python the LOCAL manifest targets (its
    ``wheels/cpXY/``), 3.11 without one. The local manifest gets only its
    version line; the package's manifest is rendered for ``python_version`` into
    the build folder (27 Oct 2026: a build rewrote E.D.'s cp313 manifest to cp311).
    """
    root_dir = Path(__file__).parent.parent
    build_dir = root_dir / "build"
    vm = VersionManager(root_dir)
    if not python_version:
        python_version = vm.manifest_python_version() or '3.11'
        print(f"🐍 Python target of the package: {python_version} "
              f"(from the local manifest's wheels; --python-version to choose)")
    target = target_for(python_version)

    # The bundled library FIRST: the manifest lists wheels by name, so the wheel
    # has to be the right one before the manifest is generated below.
    refresh_bundled_s3dgraphy(python_version)

    # Rimuovi vecchi file .blext per evitare raddoppiamenti
    print("Cleaning old .blext files...")
    for old_blext in root_dir.glob("*.blext"):
        print(f"  Removing: {old_blext.name}")
        old_blext.unlink()

    # Set mode se specificato
    if mode != 'dev':
        vm.set_mode(mode)

    # the local manifest: its version line only
    vm.update_manifest_version()
    version = vm.get_version_string(vm.load_version_config())
    # the package's manifest: rendered for its Python (wheels + Blender range)
    manifest_content = vm.render_manifest(python_version, version)
    if '{VERSION}' in manifest_content or 'id' not in manifest_content:
        raise ValueError("the package manifest contains unresolved placeholders!")

    print(f"Building EM Tools v{version} in {mode} mode for "
          f"{target['label']} (Python {python_version})...")

    # Pulisci e prepara build directory COMPLETAMENTE
    clean_build_directory(build_dir)
    
    # Copia file sorgente (ESCLUSI i vecchi wheels/build)
    copy_source_files(root_dir, build_dir)
    write_build_info(root_dir, build_dir)
    (build_dir / "blender_manifest.toml").write_text(manifest_content, encoding="utf-8")
    # only the wheels of this Python travel
    for other in (build_dir / "wheels").glob("cp*"):
        if other.is_dir() and other.name != target["cp_tag"]:
            shutil.rmtree(other)
    from check_manifest import check_path
    problems = check_path(build_dir, python_version)
    if problems:
        raise ValueError("the package manifest is not coherent:\n  - " + "\n  - ".join(problems))
    print(f"✅ Package manifest: Python {python_version}, {target['label']}")
    
    # VERIFICA WHEELS PRIMA DELLA COPIA
    wheels_dir = root_dir / "wheels"
    print(f"\n🔍 Checking wheels directory: {wheels_dir}")
    print(f"   Exists: {wheels_dir.exists()}")
    
    if wheels_dir.exists():
        wheel_files = list(wheels_dir.glob("*.whl"))
        print(f"   Wheel files found: {len(wheel_files)}")
        for wheel in wheel_files[:3]:  # Show first 3
            print(f"     - {wheel.name}")
        if len(wheel_files) > 3:
            print(f"     ... and {len(wheel_files) - 3} more")
        
        # Verifica se le wheels sono già nella build directory
        wheels_build = build_dir / "wheels"
        if wheels_build.exists():
            copied_wheels = list(wheels_build.glob("*.whl"))
            print(f"   ✅ Wheels already copied to build: {len(copied_wheels)}")
        else:
            print(f"   ❌ No wheels in build directory!")
    else:
        print("   ❌ Wheels directory not found!")
        print("   Run 'em setup' to download wheels")
    
    # Se modalità produzione e non ci sono wheels, scaricale
    if mode != 'dev' and not wheels_dir.exists():
        print(f"Production mode but no wheels found - downloading for Python {python_version}...")
        wheels_script = root_dir / "scripts" / "setup_development.py"
        subprocess.run([sys.executable, str(wheels_script), f'--python-version={python_version}'], cwd=root_dir)

    blender_tag = target['package_tag']

    # Crea il package blext con nome appropriato
    if platform and mode != 'dev':
        package_name = f"em_tools-v{version}-{platform}-{blender_tag}.blext"
    elif mode == 'dev':
        package_name = f"em_tools-v{version}{unreleased_suffix(root_dir)}.blext"
    else:
        package_name = f"em_tools-v{version}.blext"
    
    releases_dir = root_dir.parent / "EM_Tools_Releases"
    releases_dir.mkdir(exist_ok=True)
    package_path = releases_dir / package_name
    
    print(f"Creating package: {package_name}")
    
    with zipfile.ZipFile(package_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for file_path in build_dir.rglob('*'):
            if file_path.is_file():
                arc_name = file_path.relative_to(build_dir)
                zf.write(file_path, arc_name)
    
    print(f"✅ Extension built successfully: {package_path}")
    
    # Calcola e mostra la dimensione
    size_mb = package_path.stat().st_size / (1024*1024)
    print(f"📦 Size: {size_mb:.1f} MB")
    
    # Debug info sui contenuti del package
    with zipfile.ZipFile(package_path, 'r') as zf:
        files_count = len(zf.namelist())
        wheels_in_zip = [f for f in zf.namelist() if f.startswith('wheels/')]
        manifest_in_zip = [f for f in zf.namelist() if f == 'blender_manifest.toml']
        
        print(f"📊 Package contents:")
        print(f"   Total files: {files_count}")
        print(f"   Wheels included: {len(wheels_in_zip)}")
        print(f"   Manifest found: {'✅' if manifest_in_zip else '❌'}")
        
        if wheels_in_zip:
            print(f"   Wheels list:")
            for wheel in wheels_in_zip[:5]:  # Show first 5
                print(f"     - {wheel}")
            if len(wheels_in_zip) > 5:
                print(f"     ... and {len(wheels_in_zip) - 5} more")
        
        # Verify manifest content in zip
        if manifest_in_zip:
            manifest_content = zf.read('blender_manifest.toml').decode('utf-8')
            if 'wheels = [' in manifest_content:
                print(f"   Manifest wheels section: ✅ Found")
            else:
                print(f"   Manifest wheels section: ❌ Missing")
    
    return package_path, version

def main():
    import argparse

    parser = argparse.ArgumentParser(description="Build EM Tools extension")
    parser.add_argument('--mode', choices=['dev', 'rc', 'stable'], default='dev',
                       help="Build mode")
    parser.add_argument('--increment', choices=['dev_build', 'patch', 'minor', 'major'],
                       help="Increment version before building")
    parser.add_argument('--platform', choices=['windows', 'macos-intel', 'macos-arm', 'linux'],
                       help="Build for specific platform (production only)")
    parser.add_argument('--python-version', default=None,
                       help="Target Python version (3.11 / 3.13); default: the one "
                            "the local manifest's wheels target")

    args = parser.parse_args()

    # Incrementa versione se richiesto
    if args.increment:
        vm = VersionManager(Path(__file__).parent.parent)
        version = vm.increment_version(args.increment)
        print(f"Version incremented to: {version}")

    # Build extension
    package_path, version = build_extension(args.mode, args.platform, args.python_version)

    # Auto-tag per stable releases
    if args.mode == 'stable' and not args.platform:
        tag = f"v{version}"
        print(f"Creating git tag: {tag}")
        subprocess.run(['git', 'tag', tag])
        print("Remember to push the tag: git push origin --tags")

if __name__ == "__main__":
    main()