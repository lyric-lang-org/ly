import json
import json.common

// Rows are value records, retained only until the entire document is checked.
func decode_catalog(const data: [u8], var rows: [[[u8]]]) -> Status {
    var at = 0u64
    var more = json.begin_array(data, at)?
    while more {
        if len(rows) >= 1024u64 { return invalid_catalog() }
        var fields: [[u8]] = []
        var another = json.begin_array(data, at)?
        while another {
            let text = json.string_value(data, at)?
            if len(text) == 0u64 || len(fields) >= 7u64 { return invalid_catalog() }
            for c in text {
                if c < 32u8 || c > 126u8 { return invalid_catalog() }
            }
            fields.push(text)
            another = json.next_element(data, at)?
        }
        if len(fields) == 0u64 { return invalid_catalog() }
        rows.push(fields)
        more = json.next_element(data, at)?
    }
    return json.finish(data, at)
}

// Each library opens a group. Only releases in that group can be recommended.
func valid_catalog(const rows: [[[u8]]]) -> bool {
    if len(rows) < 2u64 || len(rows[0]) != 1u64 || rows[0][0] != "lyric-catalog-v1" {
        return false
    }
    var group = 0u64
    var i = 1u64
    while i < len(rows) {
        let row = rows[i]
        if len(row) < 3u64 { return false }
        if row[0] == "library" {
            if len(row) != 3u64 { return false }
            var j = 1u64
            while j < i {
                if rows[j][0] == "library" && rows[j][1] == row[1] { return false }
                j += 1
            }
            group = i
        } else {
            if group == 0u64 || row[1] != rows[group][1] { return false }
            var found = false
            var j = group + 1u64
            while j < i {
                if rows[j][0] == row[0] && rows[j][2] == row[2] { return false }
                if len(row) >= 4u64 && rows[j][0] == "release" && rows[j][2] == row[3] {
                    found = true
                }
                j += 1
            }
            if row[0] == "release" {
                if len(row) != 4u64 || (len(row[3]) != 40u64 && len(row[3]) != 64u64) { return false }
                for c in row[3] {
                    if !(c >= '0' && c <= '9') && !(c >= 'a' && c <= 'f') { return false }
                }
            } else if row[0] == "recommend" {
                if len(row) != 7u64 || !found { return false }
                if row[2] != "Legacy" && row[2] != "Stable" && row[2] != "Testing" { return false }
            } else {
                return false
            }
        }
        i += 1
    }
    return true
}
