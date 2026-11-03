// Negative integration test: a batch-5 request must not accept a batch-6 cache.
#include <autoware/tensorrt_common/tensorrt_common.hpp>
#include <iostream>
#include <memory>
#include <vector>

int main(int argc, char ** argv)
{
  if (argc != 3) return 2;
  using namespace autoware::tensorrt_common;
  TrtCommon model(TrtCommonConfig(argv[1], "fp16", argv[2]));
  const auto name = model.getIOTensorName(0);
  auto dims = model.getTensorShape(name);
  if (dims.nbDims != 4 || dims.d[0] != 6) return 3;
  dims.d[0] = 5;
  auto profiles = std::make_unique<std::vector<ProfileDims>>();
  profiles->emplace_back(name, dims, dims, dims);
  if (model.setup(std::move(profiles))) {
    std::cerr << "ERROR: incompatible profile accepted\n";
    return 1;
  }
  std::cout << "PROFILE_MISMATCH_REJECTED\n";
  return 0;
}
