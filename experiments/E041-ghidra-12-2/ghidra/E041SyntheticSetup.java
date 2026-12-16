// Generic adjusted-import control for E041's independently authored MZ fixtures.
// Arguments: <routines.tsv> <segmap.tsv to write>
import java.io.BufferedReader;
import java.io.PrintWriter;
import java.math.BigInteger;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.TreeMap;

import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.address.SegmentedAddress;
import ghidra.program.model.address.SegmentedAddressSpace;
import ghidra.program.model.lang.Register;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.ProgramContext;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.reloc.Relocation;
import ghidra.program.model.symbol.SourceType;

public class E041SyntheticSetup extends GhidraScript {
	private static final int LOADER_BASE = 0x1000;
	private static final int PARKING = 0xC000;
	private SegmentedAddressSpace space;
	private final TreeMap<Integer, Integer> map = new TreeMap<>();

	private SegmentedAddress toGhidra(long listingLinear) {
		int paragraph = (int) (listingLinear >> 4);
		int segment = map.floorKey(paragraph);
		return space.getAddress(map.get(segment), (int) (listingLinear - segment * 16L));
	}

	private int mapSegment(int original) {
		int segment = map.floorKey(original);
		return map.get(segment) + original - segment;
	}

	@Override
	public void run() throws Exception {
		String[] args = getScriptArgs();
		if (args.length != 2) {
			throw new IllegalArgumentException("usage: E041SyntheticSetup.java <routines> <segmap>");
		}
		space = (SegmentedAddressSpace) currentProgram.getAddressFactory().getDefaultAddressSpace();
		Memory memory = currentProgram.getMemory();

		// Repair only the loader's leading-byte block ownership; bytes are copied, not synthesized.
		for (MemoryBlock block : memory.getBlocks()) {
			if (!(block.getStart() instanceof SegmentedAddress start) || !block.isInitialized()) {
				continue;
			}
			int lead = start.getSegmentOffset();
			if (lead == 0) {
				continue;
			}
			if (lead > 16) {
				throw new IllegalStateException("unexpected leading bytes at " + start);
			}
			Address leadStart = start.subtract(lead);
			MemoryBlock previous = memory.getBlock(leadStart);
			byte[] bytes = new byte[lead];
			memory.getBytes(leadStart, bytes);
			if (!leadStart.equals(previous.getStart())) {
				memory.split(previous, leadStart);
			}
			memory.removeBlock(memory.getBlock(leadStart), monitor);
			Address newStart = space.getAddress(start.getSegment(), 0);
			MemoryBlock leadBlock = memory.createInitializedBlock(block.getName() + "_lead",
				newStart, lead, (byte) 0, monitor, false);
			leadBlock.setPermissions(true, true, true);
			memory.setBytes(newStart, bytes);
			String name = block.getName();
			memory.join(leadBlock, block).setName(name);
			println("E041SYNTHETIC restored " + lead + " bytes at " + newStart);
		}

		List<MemoryBlock> blocks = new ArrayList<>();
		for (MemoryBlock block : memory.getBlocks()) {
			if (block.getStart() instanceof SegmentedAddress start && start.getSegmentOffset() == 0) {
				blocks.add(block);
				map.put(start.getSegment() - LOADER_BASE, map.size() * 0x1000);
			}
		}
		for (MemoryBlock block : blocks) {
			memory.moveBlock(block, space.getAddress(block.getStart().getOffset() + PARKING * 16L), monitor);
		}
		for (MemoryBlock block : memory.getBlocks()) {
			if (block.getStart() instanceof SegmentedAddress) {
				long listingLinear = block.getStart().getOffset() - (PARKING + LOADER_BASE) * 16L;
				memory.moveBlock(block, toGhidra(listingLinear), monitor);
			}
		}
		for (java.util.Iterator<Relocation> it = currentProgram.getRelocationTable().getRelocations();
				it.hasNext();) {
			Relocation relocation = it.next();
			long[] values = relocation.getValues();
			Address site = toGhidra(values[0] * 16L + values[1]);
			int original = (int) ((values[2] - LOADER_BASE) & 0xFFFF);
			memory.setShort(site, (short) mapSegment(original));
		}

		ProgramContext context = currentProgram.getProgramContext();
		Register cs = context.getRegister("cs");
		for (MemoryBlock block : memory.getBlocks()) {
			if (block.getStart() instanceof SegmentedAddress start) {
				context.setValue(cs, block.getStart(), block.getEnd(),
					BigInteger.valueOf(start.getSegment()));
			}
		}
		try (PrintWriter writer = new PrintWriter(Files.newBufferedWriter(Path.of(args[1])))) {
			writer.println("listing_segment\tghidra_segment\tbytes");
			for (var entry : map.entrySet()) {
				writer.printf("%04X\t%04X\t0%n", entry.getKey(), entry.getValue());
			}
		}

		List<int[]> routines = new ArrayList<>();
		try (BufferedReader reader = Files.newBufferedReader(Path.of(args[0]))) {
			String line;
			while ((line = reader.readLine()) != null) {
				if (line.isEmpty() || line.startsWith(";") || line.startsWith("segment:")) {
					continue;
				}
				String[] coordinates = line.split("\\t", 2)[0].split(":");
				routines.add(new int[] { Integer.parseInt(coordinates[0], 16),
					Integer.parseInt(coordinates[1], 16) });
			}
		}
		AddressSet starts = new AddressSet();
		for (int[] routine : routines) {
			starts.add(toGhidra(routine[0] * 16L + routine[1]));
		}
		new DisassembleCommand(starts, null, true).applyTo(currentProgram, monitor);
		for (int[] routine : routines) {
			Address address = toGhidra(routine[0] * 16L + routine[1]);
			Function function = getFunctionAt(address);
			if (function == null) {
				function = createFunction(address,
					String.format("synthetic_%04X_%04X", routine[0], routine[1]));
			}
			if (function != null) {
				function.setName(String.format("synthetic_%04X_%04X", routine[0], routine[1]),
					SourceType.USER_DEFINED);
			}
		}
		println("E041SYNTHETIC segments " + map.size() + " routines " + routines.size());
	}
}
