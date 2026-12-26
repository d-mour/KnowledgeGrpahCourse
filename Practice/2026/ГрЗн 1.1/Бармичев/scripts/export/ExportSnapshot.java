import com.fasterxml.jackson.databind.ObjectMapper;
import com.github.rcd47.x2data.explorer.file.HistoryFileReader;
import com.github.rcd47.x2data.explorer.file.data.X2VersionedDatumTreeItem;
import com.github.rcd47.x2data.lib.savegame.X2SaveGameReader;
import com.github.rcd47.x2data.lib.unreal.mappings.UnrealName;
import java.lang.reflect.Modifier;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import javafx.scene.control.TreeItem;

public class ExportSnapshot {
    static Object normalize(Object value) throws Exception {
        if (value == null || value instanceof String || value instanceof Number || value instanceof Boolean)
            return value;
        if (value instanceof UnrealName name)
            return name.getOriginal();
        if (value instanceof Enum<?> item)
            return item.name();
        if (value instanceof java.time.temporal.TemporalAccessor)
            return value.toString();
        if (value instanceof ByteBuffer buffer) {
            var duplicate = buffer.duplicate();
            var bytes = new byte[duplicate.remaining()];
            duplicate.get(bytes);
            return Map.of("__unparsed_binary__",
                    true,
                    "encoding",
                    "base64",
                    "byte_count",
                    bytes.length,
                    "data",
                    Base64.getEncoder().encodeToString(bytes));
        }
        if (value instanceof Map<?, ?> map) {
            var result = new TreeMap<String, Object>();
            for (var entry : map.entrySet()) {
                String key = entry.getKey() instanceof UnrealName name ? name.getOriginal()
                                                                       : entry.getKey().toString();
                if (result.containsKey(key))
                    throw new IllegalStateException("JSON key collision: " + key);
                result.put(key, normalize(entry.getValue()));
            }
            return result;
        }
        if (value instanceof Iterable<?> values) {
            var result = new ArrayList<Object>();
            for (var child : values) result.add(normalize(child));
            return result;
        }
        if (value.getClass().isArray()) {
            var result = new ArrayList<Object>();
            for (int i = 0; i < java.lang.reflect.Array.getLength(value); i++)
                result.add(normalize(java.lang.reflect.Array.get(value, i)));
            return result;
        }
        var fields = new TreeMap<String, Object>();
        for (var field : value.getClass().getFields()) {
            if (!Modifier.isStatic(field.getModifiers()))
                fields.put(field.getName(), normalize(field.get(value)));
        }
        if (!fields.isEmpty())
            return fields;
        return Map.of(
                "__unsupported_java_type__", value.getClass().getName(), "representation", value.toString());
    }

    static Object tree(TreeItem<X2VersionedDatumTreeItem> node) throws Exception {
        var row = new LinkedHashMap<String, Object>();
        row.put("name", node.getValue().getName() == null ? null : node.getValue().getName().getOriginal());
        row.put("value", normalize(node.getValue().getValue()));
        var children = new ArrayList<Object>();
        for (var child : node.getChildren()) children.add(tree(child));
        row.put("children", children);
        return row;
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 2) {
            System.err.println("Usage: java --class-path <X2 Data Explorer/app/*> ExportSnapshot.java "
                               + "<save_file> <output.json>");
            System.exit(2);
        }
        Path source = Path.of(args[0]);
        if (!Files.isRegularFile(source))
            throw new IllegalArgumentException("Save file not found: " + source);
        Path target = Path.of(args[1]);
        if (source.toAbsolutePath().normalize().equals(target.toAbsolutePath().normalize())
                || (Files.exists(target) && Files.isSameFile(source, target))) {
            throw new IllegalArgumentException("Output path must differ from the save file.");
        }
        try (var input = FileChannel.open(source)) {
            var header = new X2SaveGameReader().readHeader(input);
            var history = new HistoryFileReader().read(input, progress -> {}, message -> {});
            var frame = history.getFrames().getLast();
            var objects = new ArrayList<Object>();
            var counts = new TreeMap<String, Integer>();
            var sortedObjects = new ArrayList<>(frame.getObjectsCombined().values());
            sortedObjects.sort(Comparator.comparingInt(object -> object.getObjectId()));
            for (var object : sortedObjects) {
                String type = object.getType().getOriginal();
                counts.merge(type, 1, Integer::sum);
                objects.add(Map.of("id",
                        object.getObjectId(),
                        "type",
                        type,
                        "removed",
                        object.isRemoved(),
                        "fields",
                        normalize(object.getFields().getValueAt(frame.getNumber()))));
            }
            var singletons = new ArrayList<Object>();
            for (var object : history.getSingletons()) {
                singletons.add(Map.of("id",
                        object.getObjectId(),
                        "type",
                        object.getType().getOriginal(),
                        "first_frame",
                        object.getFirstFrame(),
                        "property_tree",
                        tree(object.getTree())));
            }
            var problems = new ArrayList<Object>();
            for (var problem : history.getProblems()) {
                var row = new LinkedHashMap<String, Object>();
                row.put("explanation", problem.getExplanation());
                row.put("frame", problem.getFrame() == null ? null : problem.getFrame().getNumber());
                row.put("object_id", problem.getObject() == null ? null : problem.getObject().getObjectId());
                problems.add(row);
            }
            var output = new LinkedHashMap<String, Object>();
            output.put("schema_version", "1.0");
            output.put(
                    "export_scope", "latest_state_and_available_singletons; history frames are not exported");
            output.put("parser", Map.of("name", "xcom-2-data", "version", "2.0.2"));
            output.put("source",
                    Map.of("filename",
                            source.getFileName().toString(),
                            "bytes",
                            Files.size(source),
                            "sha256",
                            HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(
                                    Files.readAllBytes(source)))));
            output.put("header", normalize(header));
            output.put("history",
                    Map.of("available_frame_count",
                            history.getFrames().size(),
                            "archived_frame_count",
                            history.getNumArchivedFrames(),
                            "latest_frame",
                            frame.getNumber(),
                            "timestamp",
                            frame.getTimestamp()));
            output.put("limitations",
                    List.of("Omitted serialized fields may use game defaults.",
                            "Binary fields remain explicitly marked with their raw Base64 data.",
                            "Game rules and templates require separate sources."));
            output.put("problems", problems);
            output.put("object_counts", counts);
            output.put("objects", objects);
            output.put("singletons", singletons);
            Files.createDirectories(target.toAbsolutePath().getParent());
            new ObjectMapper().writerWithDefaultPrettyPrinter().writeValue(target.toFile(), output);
            System.out.println("Exported objects=" + objects.size() + ", singletons=" + singletons.size()
                    + ", frames=" + history.getFrames().size() + ", problems=" + problems.size());
        }
    }
}
