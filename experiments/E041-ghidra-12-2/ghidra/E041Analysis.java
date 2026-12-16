// Audit auto-analysis, then force only missing branch-source decodes as a separate control.
// Arguments: <raw output> <stock|adjusted> <branch census> <routines.tsv> [GoalSetup segmap]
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
import ghidra.program.model.address.SegmentedAddressSpace;
import ghidra.program.model.lang.Register;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;

public class E041Analysis extends GhidraScript {
	private static final int LOADER_BASE = 0x1000;

	static class Branch {
		String opcode;
		String mnemonic;
		int segment;
		int offset;
		int length;
		long displacement;
		int target;
		boolean ipWrap;
	}

	static class Routine {
		int segment;
		int offset;
	}

	SegmentedAddressSpace space;
	TreeMap<Integer, Integer> segmentMap = new TreeMap<>();
	Register cs;

	private static String clean(String value) {
		return value == null ? "" : value.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ');
	}

	private Address address(int segment, int offset) {
		Integer mapped = segmentMap.get(segment);
		if (mapped == null) {
			throw new IllegalStateException(String.format("no mapping for %04X", segment));
		}
		return space.getAddress(mapped, offset);
	}

	private String registerValue(Address address) {
		BigInteger value = cs == null ? null : currentProgram.getProgramContext().getValue(cs, address, false);
		return value == null ? "" : String.format("%04X", value.intValue() & 0xFFFF);
	}

	private String blockAt(Address address) {
		MemoryBlock block = currentProgram.getMemory().getBlock(address);
		return block == null ? "UNMAPPED" : clean(block.getName());
	}

	private String functionAt(Address address) {
		Function function = getFunctionAt(address);
		return function == null ? "" : clean(function.getName());
	}

	private String containingFunction(Address address) {
		Function function = getFunctionContaining(address);
		return function == null ? "" : clean(function.getName());
	}

	private List<Address> flows(Instruction instruction) {
		List<Address> result = new ArrayList<>();
		if (instruction != null) {
			for (Address flow : instruction.getFlows()) {
				result.add(flow);
			}
		}
		return result;
	}

	private List<Address> flowReferences(Instruction instruction) {
		List<Address> result = new ArrayList<>();
		if (instruction != null) {
			for (Reference reference : instruction.getReferencesFrom()) {
				if (reference.getReferenceType().isFlow()) {
					result.add(reference.getToAddress());
				}
			}
		}
		return result;
	}

	private static String addresses(List<Address> addresses) {
		StringBuilder result = new StringBuilder();
		for (Address address : addresses) {
			if (result.length() != 0) {
				result.append(',');
			}
			result.append(address.toString());
		}
		return result.toString();
	}

	private static String linearAddresses(List<Address> addresses) {
		StringBuilder result = new StringBuilder();
		for (Address address : addresses) {
			if (result.length() != 0) {
				result.append(',');
			}
			result.append(String.format("%08X", address.getOffset()));
		}
		return result.toString();
	}

	private static boolean containsLinear(List<Address> addresses, Address expected) {
		for (Address address : addresses) {
			if (address.getAddressSpace().equals(expected.getAddressSpace()) &&
					address.getOffset() == expected.getOffset()) {
				return true;
			}
		}
		return false;
	}

	private String functionsAt(List<Address> addresses) {
		StringBuilder result = new StringBuilder();
		for (Address address : addresses) {
			if (result.length() != 0) {
				result.append(',');
			}
			result.append(address.toString()).append('=').append(functionAt(address));
		}
		return result.toString();
	}

	private List<Branch> readBranches(Path path) throws Exception {
		List<Branch> branches = new ArrayList<>();
		try (BufferedReader reader = Files.newBufferedReader(path)) {
			String line = reader.readLine();
			while ((line = reader.readLine()) != null) {
				String[] fields = line.split("\\t", -1);
				Branch branch = new Branch();
				branch.opcode = fields[0];
				branch.mnemonic = fields[1];
				branch.segment = Integer.parseInt(fields[2], 16);
				branch.offset = Integer.parseInt(fields[3], 16);
				branch.length = Integer.parseInt(fields[4]);
				branch.displacement = Long.parseLong(fields[5]);
				branch.target = Integer.parseInt(fields[6], 16);
				branch.ipWrap = fields[7].equals("1");
				branches.add(branch);
			}
		}
		return branches;
	}

	private List<Routine> readRoutines(Path path) throws Exception {
		List<Routine> routines = new ArrayList<>();
		try (BufferedReader reader = Files.newBufferedReader(path)) {
			String line;
			while ((line = reader.readLine()) != null) {
				if (line.isEmpty() || line.startsWith(";") || line.startsWith("segment:")) {
					continue;
				}
				String[] coordinates = line.split("\\t", 2)[0].split(":");
				Routine routine = new Routine();
				routine.segment = Integer.parseInt(coordinates[0], 16);
				routine.offset = Integer.parseInt(coordinates[1], 16);
				routines.add(routine);
			}
		}
		return routines;
	}

	private void writeBranches(Path path, List<Branch> branches) throws Exception {
		try (PrintWriter writer = new PrintWriter(Files.newBufferedWriter(path))) {
			writer.println("opcode\tmnemonic\tlisting_source\tghidra_source\texpected_listing\texpected_ghidra\texpected_linear\tdecoded\tinstruction\tsource_cs\ttarget_cs\tsource_block\ttarget_block\tflows\tflow_linear\tflow_target_match\tflow_references\treference_linear\treference_target_match\tfunction_at_expected\tfunctions_at_flows\tcontaining_function\tip_wrap");
			for (Branch branch : branches) {
				Address source = address(branch.segment, branch.offset);
				Address expected = address(branch.segment, branch.target);
				Instruction instruction = currentProgram.getListing().getInstructionAt(source);
				List<Address> flows = flows(instruction);
				List<Address> references = flowReferences(instruction);
				writer.printf("%s\t%s\t%04X:%04X\t%s\t%04X:%04X\t%s\t%08X\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s%n",
					branch.opcode, branch.mnemonic, branch.segment, branch.offset, source,
					branch.segment, branch.target, expected, expected.getOffset(), instruction != null,
					instruction == null ? "" : clean(instruction.toString()), registerValue(source),
					registerValue(expected), blockAt(source), blockAt(expected), addresses(flows),
					linearAddresses(flows), containsLinear(flows, expected), addresses(references),
					linearAddresses(references), containsLinear(references, expected), functionAt(expected),
					functionsAt(flows), containingFunction(source), branch.ipWrap ? 1 : 0);
			}
		}
	}

	private void writeRoutines(Path path, List<Routine> routines) throws Exception {
		try (PrintWriter writer = new PrintWriter(Files.newBufferedWriter(path))) {
			writer.println("listing\tghidra\tblock\tdecoded\tfunction_at_entry\tcontaining_function\tcs\treference_count\treference_sources");
			for (Routine routine : routines) {
				Address expected = address(routine.segment, routine.offset);
				Instruction instruction = currentProgram.getListing().getInstructionAt(expected);
				int count = 0;
				StringBuilder sources = new StringBuilder();
				for (ReferenceIterator it = currentProgram.getReferenceManager().getReferencesTo(expected); it.hasNext();) {
					Reference reference = it.next();
					count++;
					if (sources.length() < 4000) {
						if (sources.length() != 0) {
							sources.append(',');
						}
						sources.append(reference.getFromAddress()).append(':').append(reference.getReferenceType());
					}
				}
				writer.printf("%04X:%04X\t%s\t%s\t%s\t%s\t%s\t%s\t%d\t%s%n",
					routine.segment, routine.offset, expected, blockAt(expected), instruction != null,
					functionAt(expected), containingFunction(expected), registerValue(expected), count,
					clean(sources.toString()));
			}
		}
	}

	@Override
	public void run() throws Exception {
		String[] args = getScriptArgs();
		if (args.length < 4 || args.length > 5) {
			throw new IllegalArgumentException(
				"usage: E041Analysis.java <output> <stock|adjusted> <census> <routines> [segmap]");
		}
		Path output = Path.of(args[0]);
		Files.createDirectories(output);
		String mode = args[1];
		if (!mode.equals("stock") && !mode.equals("adjusted")) {
			throw new IllegalArgumentException("unknown mode " + mode);
		}
		space = (SegmentedAddressSpace) currentProgram.getAddressFactory().getDefaultAddressSpace();
		cs = currentProgram.getProgramContext().getRegister("cs");
		List<Branch> branches = readBranches(Path.of(args[2]));
		List<Routine> routines = readRoutines(Path.of(args[3]));
		TreeMap<Integer, Integer> listingSegments = new TreeMap<>();
		for (Branch branch : branches) {
			listingSegments.put(branch.segment, 0);
		}
		for (Routine routine : routines) {
			listingSegments.put(routine.segment, 0);
		}
		if (mode.equals("stock")) {
			for (int segment : listingSegments.keySet()) {
				segmentMap.put(segment, LOADER_BASE + segment);
			}
		}
		else {
			if (args.length != 5) {
				throw new IllegalArgumentException("adjusted mode needs GoalSetup's segmap");
			}
			try (BufferedReader reader = Files.newBufferedReader(Path.of(args[4]))) {
				String line = reader.readLine();
				while ((line = reader.readLine()) != null) {
					String[] fields = line.split("\\t");
					segmentMap.put(Integer.parseInt(fields[0], 16), Integer.parseInt(fields[1], 16));
				}
			}
		}

		writeBranches(output.resolve("branches-auto.tsv"), branches);
		writeRoutines(output.resolve("routines-auto.tsv"), routines);

		AddressSet missing = new AddressSet();
		for (Branch branch : branches) {
			Address source = address(branch.segment, branch.offset);
			if (currentProgram.getListing().getInstructionAt(source) == null) {
				missing.add(source);
			}
		}
		if (!missing.isEmpty()) {
			new DisassembleCommand(missing, null, true).applyTo(currentProgram, monitor);
		}
		writeBranches(output.resolve("branches-forced.tsv"), branches);
		writeRoutines(output.resolve("routines-forced.tsv"), routines);
		println("E041ANALYSIS branches " + branches.size() + " routines " + routines.size() +
			" forced_sources " + missing.getNumAddresses());
	}
}
