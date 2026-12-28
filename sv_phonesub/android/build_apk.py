"""Builds ../../nabla-subscreen.apk. Usage: python build_apk.py <tools folder>
The tools folder holds the unpacked JDK 17, Android build-tools and platform (android.jar)."""
import glob, os, subprocess, sys, tempfile, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); T = os.path.abspath(sys.argv[1])
def tool(p):
    hits = glob.glob(os.path.join(T, '**', p), recursive=True)
    assert hits, f'{p} not found in {T}'
    return hits[0]
java, aapt, jar = tool('bin/java.exe'), tool('aapt2.exe'), tool('android.jar')
OUT = os.path.join(HERE, '..', '..', 'nabla-subscreen.apk'); KEY = os.path.join(HERE, 'signing.keystore')
def run(*a): subprocess.run(a, check=True, cwd=HERE)
with tempfile.TemporaryDirectory() as W:
    w = lambda n: os.path.join(W, n)
    run(aapt, 'compile', '--dir', 'res', '-o', w('res.zip'))
    run(aapt, 'link', '-I', jar, '--manifest', 'AndroidManifest.xml', '-o', w('a.apk'), w('res.zip'))
    run(tool('bin/javac.exe'), '-Xlint:all,-deprecation,-options', '-source', '8', '-target', '8', '-bootclasspath', jar, '-encoding', 'UTF-8',
        '-d', w('cls'), 'src/nabla/subscreen/MainActivity.java')
    run(java, '-cp', tool('d8.jar'), 'com.android.tools.r8.D8', '--release', '--min-api', '21', '--lib', jar,
        '--output', W, *glob.glob(w('cls/**/*.class'), recursive=True))
    with zipfile.ZipFile(w('a.apk'), 'a', zipfile.ZIP_DEFLATED) as z: z.write(w('classes.dex'), 'classes.dex')
    run(tool('zipalign.exe'), '-f', '4', w('a.apk'), w('b.apk'))
    if not os.path.exists(KEY):   # keep this file: updates only install over an app signed with the same key
        run(tool('bin/keytool.exe'), '-genkeypair', '-keystore', KEY, '-storepass', 'android', '-alias', 'k', '-dname', 'CN=NABLA Subscreen',
            '-keyalg', 'RSA', '-keysize', '2048', '-validity', '10000')
    sign = (java, '-jar', tool('apksigner.jar'))
    run(*sign, 'sign', '--ks', KEY, '--ks-pass', 'pass:android', '--out', OUT, w('b.apk'))
    run(*sign, 'verify', '--verbose', '--min-sdk-version', '21', OUT)
print(os.path.getsize(OUT), 'bytes')
