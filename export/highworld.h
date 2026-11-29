#pragma once
#include <QByteArray>
#include <QString>
#include <functional>

// The "tmc_tall" world datapack: overrides minecraft:dimension_type/overworld.json so the server builds the
// overworld as kWorldMinY..kWorldMaxY (see export/worldy.h) instead of the vanilla -64..319. The dimension_type
// JSON is one union file for every game (see export/highworld.cpp); only the pack metadata is family-specific.
void addTallWorldDatapack(const std::function<void(const QString&, const QByteArray&)>& addEntry, bool legacy);
