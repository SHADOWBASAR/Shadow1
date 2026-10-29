with open("/mnt/disks/shadow-data/Shadow1/external_frameworks/belobog/crates/belobog/src/lib.rs", "r") as f:
    c = f.read()
c = c.replace("pub mod db;", "pub use belobog_fork::db;")
with open("/mnt/disks/shadow-data/Shadow1/external_frameworks/belobog/crates/belobog/src/lib.rs", "w") as f:
    f.write(c)

with open("/mnt/disks/shadow-data/Shadow1/external_frameworks/belobog/crates/belobog/src/input.rs", "r") as f:
    lines = f.readlines()

out = []
i = 0
while i < len(lines):
    line = lines[i]
    if "Command::MoveCall(mc) => {" in line:
        out.append(line)
        i += 1
        # copy let args = fmt_arguments(&mc.arguments);
        out.append(lines[i])
        i += 1
        # insert let type_args = ...
        out.append("                    let type_args = if mc.type_arguments.is_empty() {\n")
        out.append("                        String::new()\n")
        out.append("                    } else {\n")
        out.append("                        format!(\n")
        out.append("                            \"<{}>\",\n")
        out.append("                            mc.type_arguments\n")
        out.append("                                .iter()\n")
        out.append("                                .map(|t| t.to_canonical_string(true))\n")
        out.append("                                .join(\",\")\n")
        out.append("                        )\n")
        out.append("                    };\n")
        # skip old format!(...) down to args.into_iter().join(",")
        while i < len(lines) and "format!(" not in lines[i]:
            i += 1
        # skip format!( and &mc.package, &mc.module, &mc.function, if mc.type_arguments...
        while i < len(lines) and "args.into_iter().join" not in lines[i]:
            i += 1
        # now write new format call
        out.append("                    format!(\n")
        out.append("                        \"MoveCall({}:{}:{}{}({}))\",\n")
        out.append("                        &mc.package,\n")
        out.append("                        &mc.module,\n")
        out.append("                        &mc.function,\n")
        out.append("                        type_args,\n")
        out.append("                        args.into_iter().join(\",\")\n")
        out.append("                    )\n")
        i += 2 # skip args.into_iter... and closing )
        continue
    out.append(line)
    i += 1

with open("/mnt/disks/shadow-data/Shadow1/external_frameworks/belobog/crates/belobog/src/input.rs", "w") as f:
    f.writelines(out)

print("Patch applied successfully.")
