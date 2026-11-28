#!/data/data/com.termux/files/usr/bin/bash
# Builds build/lzy.apk without Gradle.  Run:  bash build.sh
set -euo pipefail
cd "$(dirname "$0")"

die() { echo "ERROR: $*" >&2; exit 1; }
ANDROID_JAR="${ANDROID_JAR:-$HOME/.lzy-sdk/android-34.jar}"
[ -f "$ANDROID_JAR" ] || die "android.jar nahi mila. Pehle: bash setup-termux.sh"
for t in java javac jar keytool kotlinc aapt2 d8 apksigner; do
    command -v "$t" >/dev/null || die "$t nahi mila. Pehle: bash setup-termux.sh"
done

STDLIB="${KOTLIN_STDLIB:-}"
if [ -z "$STDLIB" ]; then
    KOTLIN_BIN="$(readlink -f "$(command -v kotlinc)")"
    STDLIB="$(dirname "$(dirname "$KOTLIN_BIN")")/lib/kotlin-stdlib.jar"
    [ -f "$STDLIB" ] || STDLIB="$(find "${PREFIX:-/usr}" -name kotlin-stdlib.jar 2>/dev/null | head -n 1)"
fi
[ -f "$STDLIB" ] || die "kotlin-stdlib.jar nahi mila. KOTLIN_STDLIB=/path bash build.sh"

rm -rf build
mkdir -p build/gen build/classes build/dex

echo "==> 1/5 Resources"
aapt2 compile --dir app/res -o build/res.zip
aapt2 link -o build/base.apk -I "$ANDROID_JAR" --manifest app/AndroidManifest.xml --java build/gen \
    --min-sdk-version 26 --target-sdk-version 34 --version-code 1 --version-name 1.0 build/res.zip
javac -nowarn --release 8 -d build/classes $(find build/gen -name '*.java')

echo "==> 2/5 Kotlin compile (phone par kuch minute lag sakte hain)"
JAVA_OPTS="${JAVA_OPTS:--Xmx1g}" kotlinc -no-jdk -classpath "$ANDROID_JAR:build/classes" -jvm-target 1.8 \
    -Xlambdas=class -Xsam-conversions=class -Xstring-concat=inline \
    -d build/classes $(find app/src -name '*.kt')
jar cf build/classes.jar -C build/classes .

echo "==> 3/5 DEX"
d8 --release --min-api 26 --lib "$ANDROID_JAR" --output build/dex build/classes.jar "$STDLIB"

echo "==> 4/5 APK pack"
java tools/ApkPack.java build/base.apk build/aligned.apk build/dex/*.dex

echo "==> 5/5 Sign"
# The signing key lives outside the project. Back it up: updates must be signed with the same key.
KEY_DIR="${LZY_KEY_DIR:-$HOME/.lzy-keys}"
mkdir -p "$KEY_DIR"
chmod 700 "$KEY_DIR"
if [ ! -f "$KEY_DIR/lzy.keystore" ]; then
    (umask 077; head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$KEY_DIR/password")
    keytool -genkeypair -keystore "$KEY_DIR/lzy.keystore" -storetype PKCS12 -alias lzy -keyalg RSA -keysize 2048 \
        -validity 10000 -dname "CN=LZY" -storepass:file "$KEY_DIR/password" -keypass:file "$KEY_DIR/password"
fi
apksigner sign --ks "$KEY_DIR/lzy.keystore" --ks-key-alias lzy --ks-pass "file:$KEY_DIR/password" \
    --out build/lzy.apk build/aligned.apk
apksigner verify build/lzy.apk

echo
echo "APK ban gaya: $(pwd)/build/lzy.apk"
if [ -d "$HOME/storage/downloads" ]; then
    cp build/lzy.apk "$HOME/storage/downloads/lzy.apk"
    echo "Copy: phone ke Download folder mein lzy.apk (file manager se kholkar install karein)"
else
    echo "Download folder mein copy ke liye ek baar 'termux-setup-storage' chalayen, phir dobara build karein."
fi
