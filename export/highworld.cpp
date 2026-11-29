#include "export/highworld.h"

// The dimension_type JSON schema of minecraft:overworld changed twice: the old games (<= 1.21.5, pack
// format < 82) spell the sky through "effects"/"ultrawarm"/"natural", the newer 1.21.x (format 82..100)
// replaced that pair with the "attributes" block and "timelines", and 26.x (101+) swaps two more fields
// for a clock and a dragon switch. Unknown TOP-LEVEL fields are ignored (proved live: 1.21.0 parses a
// file carrying "attributes", 1.21.11 parses the old-schema file, 26.x parses the union), so ONE union
// file - every top-level field of all three codecs at once - gives each game its own sky with no
// switching at all, in both export families. Switching attempts all died, each death logged by a live
// server:
//  - pack FORMAT overlays: the entry key "formats" is REQUIRED below format 82 and KILLS the whole
//    overlays section from 82 up ("key formats is deprecated starting from pack format 82"); an entry
//    without it breaks the metadata parse on 1.21.0. When the section died, 1.21.11 fell back to the
//    old-schema base, which has no "timelines" - void sky, no daylight (an owner report).
//  - a second pack inside the SAME export, gated by "supported_formats"/"min_format": the games NEVER
//    skip a world datapack's files for its declared format - 1.21.0 and 1.21.11 loaded a pack declaring
//    format 101 anyway and choked on the 26.x-only dimension file, and one unparsable registry element
//    puts the whole world into "Failed to load datapacks, can't proceed". A file a game must not see
//    cannot be hidden by format metadata; it must not be in the export at all.
// The pack METADATA does branch by family then (like osmc_enc and tmc_lairs do), and the rules the
// games enforce on it (all proven live): old games read "pack_format" only; 1.21.11 demands a legacy
// "supported_formats" whenever the declared range dips below 82 ("game versions supporting formats 17
// to 81 require a supported_formats field") yet rejects the same key as deprecated when the range is
// modern, and rejects a "pack_format" outside the declared range ("declared main format is 48"). So
// the 1.21.x export spells the legacy way (pack_format 48 + supported_formats + min/max_format arrays
// starting at 48) and the 26.x export the modern way (pack_format 101 + min/max_format from 101).
// The union file itself carries only fields all three codecs tolerate: the 26.x attributes stay vanilla
// 1.21.11's set (the attributes map is parsed strictly by 1.21.11), and 26.x defaults (straw bed rule,
// ambient light color) are left to the game. All copies widen the world to kWorldMinY..kWorldMaxY
// (export/worldy.h): height 720 from min_y -64, valid since 1.18.2, so the pack loads from data pack
// format 48 (Minecraft 1.21.0) through 26.x.
namespace
{
const char kPackMetaLegacy[] = R"({
  "pack": {
    "description": "OSMC extended build height",
    "pack_format": 48,
    "supported_formats": { "min_inclusive": 48, "max_inclusive": 100 },
    "min_format": [48, 0],
    "max_format": [100, 2147483647]
  }
})";

const char kPackMeta26[] = R"({
  "pack": {
    "description": "OSMC extended build height",
    "pack_format": 101,
    "min_format": [101, 0],
    "max_format": [2147483647, 2147483647]
  }
})";

// every top-level field of all three schema generations at once: the games read their own and ignore
// the rest (verified on live servers 1.21.0, 1.21.11 and 26.3; the attributes/timelines block is the
// vanilla 1.21.11 overworld.json taken out of that server's jar, the clock/dragon pair the vanilla
// 26.3 one, only the height lines are ours)
const char kBase[] = R"({
  "ambient_light": 0.0,
  "attributes": {
    "minecraft:audio/ambient_sounds": {
      "mood": {
        "block_search_extent": 8,
        "offset": 2.0,
        "sound": "minecraft:ambient.cave",
        "tick_delay": 6000
      }
    },
    "minecraft:audio/background_music": {
      "creative": {
        "max_delay": 24000,
        "min_delay": 12000,
        "sound": "minecraft:music.creative"
      },
      "default": {
        "max_delay": 24000,
        "min_delay": 12000,
        "sound": "minecraft:music.game"
      }
    },
    "minecraft:gameplay/bed_rule": {
      "can_set_spawn": "always",
      "can_sleep": "when_dark",
      "error_message": {
        "translate": "block.minecraft.bed.no_sleep"
      }
    },
    "minecraft:gameplay/nether_portal_spawns_piglin": true,
    "minecraft:gameplay/respawn_anchor_works": false,
    "minecraft:visual/cloud_color": "#ccffffff",
    "minecraft:visual/cloud_height": 192.33,
    "minecraft:visual/fog_color": "#c0d8ff",
    "minecraft:visual/sky_color": "#78a7ff"
  },
  "bed_works": true,
  "coordinate_scale": 1.0,
  "default_clock": "minecraft:overworld",
  "effects": "minecraft:overworld",
  "has_ceiling": false,
  "has_ender_dragon_fight": false,
  "has_raids": true,
  "has_skylight": true,
  "height": 720,
  "infiniburn": "#minecraft:infiniburn_overworld",
  "logical_height": 720,
  "min_y": -64,
  "monster_spawn_block_light_limit": 0,
  "monster_spawn_light_level": {
    "max_inclusive": 7,
    "min_inclusive": 0,
    "type": "minecraft:uniform"
  },
  "natural": true,
  "piglin_safe": false,
  "respawn_anchor_works": false,
  "timelines": "#minecraft:in_overworld",
  "ultrawarm": false
})";
}

void addTallWorldDatapack(const std::function<void(const QString&, const QByteArray&)>& addEntry, bool legacy)
{
    addEntry(QStringLiteral("datapacks/tmc_tall/pack.mcmeta"), QByteArray(legacy ? kPackMetaLegacy : kPackMeta26));
    addEntry(QStringLiteral("datapacks/tmc_tall/data/minecraft/dimension_type/overworld.json"), QByteArray(kBase));
}
