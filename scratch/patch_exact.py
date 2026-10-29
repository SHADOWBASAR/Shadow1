with open("/mnt/disks/shadow-data/Shadow1/external_frameworks/belobog/crates/belobog/src/input.rs", "r") as f:
    text = f.read()

old_block = """                Command::MoveCall(mc) => {
                    let args = fmt_arguments(&mc.arguments);

                    format!(
                        "MoveCall({}:{}:{}{}({}))",
                        &mc.package,
                        &mc.module,
                        &mc.function,
                        if mc.type_arguments.is_empty() {
                            ""
                        } else {
                            &format!(
                                "<{}>",
                                mc.type_arguments
                                    .iter()
                                    .map(|t| t.to_canonical_string(true))
                                    .join(",")
                            )
                        },
                        args.into_iter().join(",")
                    )
                }"""

new_block = """                Command::MoveCall(mc) => {
                    let args = fmt_arguments(&mc.arguments);
                    let type_args_buf = if mc.type_arguments.is_empty() {
                        String::new()
                    } else {
                        format!(
                            "<{}>",
                            mc.type_arguments
                                .iter()
                                .map(|t| t.to_canonical_string(true))
                                .join(",")
                        )
                    };

                    format!(
                        "MoveCall({}:{}:{}{}({}))",
                        &mc.package,
                        &mc.module,
                        &mc.function,
                        type_args_buf,
                        args.into_iter().join(",")
                    )
                }"""

assert old_block in text, "old_block not found in input.rs"
text = text.replace(old_block, new_block, 1)

with open("/mnt/disks/shadow-data/Shadow1/external_frameworks/belobog/crates/belobog/src/input.rs", "w") as f:
    f.write(text)

print("Exact replacement in input.rs succeeded!")
