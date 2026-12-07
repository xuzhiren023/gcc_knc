#include <iostream>
#include <string>

#if defined(SIMDJSON_WORKLOAD)
#include "simdjson.h"

int main(int argc, char **argv) {
    if (argc != 2)
        return 1;
    simdjson::dom::parser parser;
    simdjson::dom::array records;
    if (parser.load(argv[1]).get(records))
        return 1;
    for (auto record : records) {
        std::string_view name;
        int64_t value;
        if (record["name"].get(name) || record["value"].get(value))
            return 1;
        std::cout << name << ' ' << value << '\n';
    }
}
#else
#include <memory>
#include <leveldb/db.h>
#include <leveldb/write_batch.h>

int main() {
    leveldb::Options options;
    options.create_if_missing = true;
    leveldb::DB *opened = nullptr;
    if (!leveldb::DB::Open(options, "workload.db", &opened).ok())
        return 1;
    std::unique_ptr<leveldb::DB> db(opened);
    leveldb::WriteBatch batch;
    std::string line;
    unsigned row = 0;
    while (std::getline(std::cin, line)) {
        batch.Put(std::to_string(row % 1024), line);
        if (++row % 128 == 0) {
            if (!db->Write({}, &batch).ok())
                return 1;
            batch.Clear();
        }
    }
    if (std::cin.bad() || !db->Write({}, &batch).ok())
        return 1;
    std::unique_ptr<leveldb::Iterator> iterator(db->NewIterator({}));
    for (iterator->SeekToFirst(); iterator->Valid(); iterator->Next())
        std::cout << iterator->key().ToString() << ' ' << iterator->value().ToString() << '\n';
    return iterator->status().ok() ? 0 : 1;
}
#endif
