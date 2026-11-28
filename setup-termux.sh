#!/data/data/com.termux/files/usr/bin/bash
# Installs everything needed to build LZY inside Termux. Run once:  bash setup-termux.sh
set -euo pipefail

die() { echo "ERROR: $*" >&2; exit 1; }
command -v pkg >/dev/null || die "Yeh script Termux ke andar chalani hai (F-Droid ya GitHub wala Termux)."

SDK_DIR="$HOME/.lzy-sdk"
JAR="$SDK_DIR/android-34.jar"

echo "==> Termux packages update"
pkg update -y
pkg upgrade -y -o Dpkg::Options::="--force-confold"

echo "==> Java, Kotlin aur Android build tools"
pkg install -y openjdk-21 || pkg install -y openjdk-17 || die "Java install nahi hua"
for p in kotlin aapt2 d8 apksigner curl unzip; do
    pkg install -y "$p" || die "'$p' install nahi hua. 'pkg update' karke dobara chalayen."
done

# API 34 is used because Termux's aapt2 has had trouble loading newer android.jar files.
valid_jar() { unzip -l "$1" android/app/Activity.class >/dev/null 2>&1; }

mkdir -p "$SDK_DIR"
if [ -f "$JAR" ] && valid_jar "$JAR"; then
    echo "==> android.jar pehle se hai"
elif [ -n "${ANDROID_JAR:-}" ]; then
    valid_jar "$ANDROID_JAR" || die "ANDROID_JAR sahi android.jar nahi hai: $ANDROID_JAR"
    cp "$ANDROID_JAR" "$JAR"
else
    echo "==> Android 34 platform download (Google se, lagbhag 60 MB)"
    echo "    Download karne par Android SDK license lagu hota hai: https://developer.android.com/studio/terms"
    TMP="$(mktemp -d)"
    trap 'rm -rf "$TMP"' EXIT
    ok=0
    for name in platform-34-ext7_r03.zip platform-34-ext7_r02.zip platform-34_r03.zip; do
        if curl -fL --retry 3 -o "$TMP/platform.zip" "https://dl.google.com/android/repository/$name"; then
            if unzip -p "$TMP/platform.zip" '*/android.jar' > "$TMP/android.jar" && valid_jar "$TMP/android.jar"; then
                mv "$TMP/android.jar" "$JAR"
                ok=1
                break
            fi
        fi
    done
    [ "$ok" = 1 ] || die "android.jar download nahi hua. Android 34 ka android.jar khud rakh kar chalayen:
    ANDROID_JAR=/path/android.jar bash setup-termux.sh"
fi

echo "==> Check"
for t in java javac jar keytool kotlinc aapt2 d8 apksigner; do
    command -v "$t" >/dev/null || die "$t nahi mila"
done
echo
echo "Setup ho gaya. Ab chalayen:  bash build.sh"
