// Record the freshly loaded MZ image before any project repair or auto-analysis.
// Arguments: <raw output directory> <unpacked input> <header bytes>
import java.io.PrintWriter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.SegmentedAddressSpace;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.reloc.Relocation;

public class E041Load extends GhidraScript {
	private static final int LOADER_BASE = 0x1000;

	private static String hex(byte[] bytes) {
		StringBuilder out = new StringBuilder();
		for (byte value : bytes) {
			out.append(String.format("%02X", value));
		}
		return out.toString();
	}

	private static String clean(String value) {
		return value == null ? "" : value.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ');
	}

	@Override
	public void run() throws Exception {
		String[] args = getScriptArgs();
		if (args.length < 3 || args.length > 4) {
			throw new IllegalArgumentException(
				"usage: E041Load.java <output> <unpacked> <header bytes> [probes.tsv]");
		}
		Path output = Path.of(args[0]);
		Files.createDirectories(output);
		byte[] file = Files.readAllBytes(Path.of(args[1]));
		int header = Integer.parseInt(args[2]);
		Memory memory = currentProgram.getMemory();
		SegmentedAddressSpace space = (SegmentedAddressSpace)
			currentProgram.getAddressFactory().getDefaultAddressSpace();

		try (PrintWriter writer = new PrintWriter(Files.newBufferedWriter(output.resolve("load-blocks.tsv")))) {
			writer.println("name\tstart\tend\tlinear_start\tlinear_end\tsize\tinitialized\tpermissions\tsource");
			for (MemoryBlock block : memory.getBlocks()) {
				writer.printf("%s\t%s\t%s\t%08X\t%08X\t%d\t%s\t%s%s%s\t%s%n",
					clean(block.getName()), block.getStart(), block.getEnd(),
					block.getStart().getOffset(), block.getEnd().getOffset(), block.getSize(),
					block.isInitialized(), block.isRead() ? "r" : "-", block.isWrite() ? "w" : "-",
					block.isExecute() ? "x" : "-", clean(block.getSourceName()));
			}
		}

		List<String[]> probes = new ArrayList<>();
		if (args.length == 4) {
			try (var reader = Files.newBufferedReader(Path.of(args[3]))) {
				String line = reader.readLine();
				while ((line = reader.readLine()) != null) {
					probes.add(line.split("\\t", -1));
				}
			}
		}
		else {
			probes.add(new String[] { "ordinary", "000E", "054B", "3" });
			probes.add(new String[] { "crossing", "0791", "2581", "3" });
			probes.add(new String[] { "wrap", "1771", "9810", "3" });
			probes.add(new String[] { "segment-repair", "2138", "0000", "16" });
			probes.add(new String[] { "unaffected-neighbor", "2139", "0000", "16" });
		}
		try (PrintWriter writer = new PrintWriter(Files.newBufferedWriter(output.resolve("load-probes.tsv")))) {
			writer.println("case\tlisting\tghidra\tblock\tblock_start\tblock_end\tlength\tfile_bytes\tmemory_bytes\tbytes_equal");
			for (String[] probe : probes) {
				int segment = Integer.parseInt(probe[1], 16);
				int offset = Integer.parseInt(probe[2], 16);
				int length = Integer.parseInt(probe[3]);
				Address address = space.getAddress(LOADER_BASE + segment, offset);
				byte[] expected = new byte[length];
				byte[] observed = new byte[length];
				int image = header + segment * 16 + offset;
				System.arraycopy(file, image, expected, 0, length);
				memory.getBytes(address, observed);
				MemoryBlock block = memory.getBlock(address);
				writer.printf("%s\t%s:%s\t%s\t%s\t%s\t%s\t%d\t%s\t%s\t%s%n",
					probe[0], probe[1], probe[2], address, block == null ? "UNMAPPED" : clean(block.getName()),
					block == null ? "" : block.getStart(), block == null ? "" : block.getEnd(), length,
					hex(expected), hex(observed), java.util.Arrays.equals(expected, observed));
			}
		}

		int relocations = 0;
		for (Iterator<Relocation> it = currentProgram.getRelocationTable().getRelocations(); it.hasNext();) {
			it.next();
			relocations++;
		}
		try (PrintWriter writer = new PrintWriter(Files.newBufferedWriter(output.resolve("load-summary.tsv")))) {
			writer.println("key\tvalue");
			writer.println("language\t" + currentProgram.getLanguageID());
			writer.println("compiler_spec\t" + currentProgram.getCompilerSpec().getCompilerSpecID());
			writer.println("blocks\t" + memory.getBlocks().length);
			writer.println("relocations\t" + relocations);
			writer.println("executable_sha256\t" + currentProgram.getExecutableSHA256());
		}
		println("E041LOAD blocks " + memory.getBlocks().length + " relocations " + relocations);
	}
}
