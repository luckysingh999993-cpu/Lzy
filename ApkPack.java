import java.io.*;
import java.util.*;
import java.util.zip.*;

/** Adds dex files to the APK from aapt2 and aligns uncompressed entries to 4 bytes (what zipalign does). */
public class ApkPack {
    private static long offset = 0;

    public static void main(String[] args) throws IOException {
        if (args.length < 3) throw new IllegalArgumentException("usage: ApkPack base.apk out.apk classes.dex...");
        OutputStream counting = new FilterOutputStream(new BufferedOutputStream(new FileOutputStream(args[1]))) {
            @Override public void write(int b) throws IOException { out.write(b); offset++; }
            @Override public void write(byte[] b, int off, int len) throws IOException { out.write(b, off, len); offset += len; }
        };
        try (ZipFile base = new ZipFile(args[0]); ZipOutputStream zip = new ZipOutputStream(counting)) {
            for (ZipEntry entry : Collections.list(base.entries())) {
                try (InputStream in = base.getInputStream(entry)) {
                    add(zip, entry.getName(), in.readAllBytes(), entry.getMethod() == ZipEntry.STORED);
                }
            }
            for (int i = 2; i < args.length; i++) {
                File dex = new File(args[i]);
                try (InputStream in = new FileInputStream(dex)) { add(zip, dex.getName(), in.readAllBytes(), false); }
            }
        }
    }

    private static void add(ZipOutputStream zip, String name, byte[] data, boolean stored) throws IOException {
        ZipEntry entry = new ZipEntry(name);
        entry.setTime(1600000000000L);
        if (stored) {
            CRC32 crc = new CRC32();
            crc.update(data);
            entry.setMethod(ZipEntry.STORED);
            entry.setSize(data.length);
            entry.setCompressedSize(data.length);
            entry.setCrc(crc.getValue());
            long dataStart = offset + 30 + name.getBytes("UTF-8").length;
            entry.setExtra(new byte[(int) ((4 - dataStart % 4) % 4)]);
        }
        zip.putNextEntry(entry);
        zip.write(data);
        zip.closeEntry();
    }
}
