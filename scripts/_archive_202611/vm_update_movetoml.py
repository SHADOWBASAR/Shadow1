toml_content = """[package]
name = "navi_prime_defensive_audit"
edition = "2024.beta"

[dependencies]

[addresses]
navi_prime = "0x8920194829038471928374918237491827391827391827391827391827391827"
cetus = "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
"""
with open("/mnt/disks/shadow-data/packages/navi_prime_defensive_audit/Move.toml", "w") as f:
    f.write(toml_content)
print("Updated Move.toml successfully")
