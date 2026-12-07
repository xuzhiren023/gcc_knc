#include <iostream>
#include <nlohmann/json.hpp>

int main() {
    using Json = nlohmann::json;
    const auto value = Json::parse(std::cin);
    if (Json::from_cbor(Json::to_cbor(value)) != value
        || Json::from_msgpack(Json::to_msgpack(value)) != value)
        return 1;
    std::cout << value.dump() << '\n';
}
