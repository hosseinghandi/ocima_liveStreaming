from pathlib import Path

# Known SDK installation paths (in order of preference)
candidate_paths = [
        Path(r"C:\Program Files\OMRON_SENTECH\SentechSDK\v1_2\x64\bin"),
        Path(r"C:\Program Files (x86)\OMRON_SENTECH\SentechSDK\v1_2\Win32\bin"),
        Path(r"C:\Program Files\Common Files\OMRON_SENTECH\StApi\v1_2\x64\bin"),
    ]
# GenICam path (usually shared)
genicam_bin = Path(r"C:\Program Files\Common Files\OMRON_SENTECH\GenICam\v3_4\x64\bin")
    

def find_sdk_path():
    for stapi_bin in candidate_paths:
        if stapi_bin.exists():
            sdk_path = str(stapi_bin)
            if genicam_bin.exists():
                sdk_path += ';' + str(genicam_bin)
            print(f"path:{sdk_path}")
            return sdk_path
    # None found
    raise SystemExit(
        "SentechSDK v1.2 non trovato nei percorsi standard.\n"
        "Installare SentechSDK v1.2 di Omron.\n"
        f"Percorsi verificati: {', '.join(str(p.parent.parent) for p in candidate_paths)}"
    )
