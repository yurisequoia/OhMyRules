# OhMyRules

从同一份上游快照生成 Loon、Mihomo、Surge 规则和 Xray 专用的 `ohmyrules.dat`。仓库只维护规则与构建工具，客户端策略、节点、服务器出口和个人配置独立管理。

## 获取规则

客户端文件位于 `master` 分支。将下表的相对路径接在 [Raw 根地址](https://raw.githubusercontent.com/yurisequoia/OhMyRules/master/) 后即可订阅。自建镜像可以直接沿用相同目录结构。

| 路径 | 内容 |
| --- | --- |
| `{loon,mihomo,surge}/domainset/*.list` | Loon 使用 DOMAIN 或 DOMAIN-SUFFIX，Mihomo 使用 domain/text，Surge 使用 DOMAIN-SET |
| `{loon,mihomo,surge}/non_ip/*.list` | 无需解析 IP 的规则 |
| `{loon,mihomo,surge}/ip/*.list` | IP 和 ASN 规则。Mihomo 的 china_ip、china_ip_ipv6 使用 ipcidr/text，其余使用 classical/text |
| `{loon,surge}/geosite/*.list` | 为 Loon 和 Surge 提取的 GeoSite 专项规则 |

例如 [Loon PayPal](https://raw.githubusercontent.com/yurisequoia/OhMyRules/master/loon/geosite/paypal.list)、[Mihomo CDN](https://raw.githubusercontent.com/yurisequoia/OhMyRules/master/mihomo/domainset/cdn.list)、[Surge CDN](https://raw.githubusercontent.com/yurisequoia/OhMyRules/master/surge/domainset/cdn.list)。

主规则采用 [SukkaW/Surge](https://github.com/SukkaW/Surge) 的 [发布仓库](https://github.com/SukkaLab/ruleset.skk.moe)。按上游 README 的业务顺序引用，域名规则排在 IP、ASN 和 GEOIP 规则之前。专项规则是否启用、优先级和目标策略由各客户端决定。

### 专项规则

[MetaCubeX 完整版 GeoSite](https://github.com/MetaCubeX/meta-rules-dat) 提供以下分类。修改 [CATEGORIES](scripts/special.py) 可以添加分类。提取时保留精确、后缀、关键词匹配的区别，按属性筛选后去重。选中的规则遇到不支持的类型会中止构建。

Mihomo 直接用原生 `GEOSITE` 匹配下表分类，包含 `@cn` 属性筛选。GeoIP 由内核读取 MMDB 或 DAT。仓库保留 Sukka 提供的 Mihomo 域名和 IP 规则，不为 Mihomo 生成 GeoSite 或 GeoIP 文本副本。

| Loon / Surge 文件名 | GeoSite 分类 |
| --- | --- |
| `paypal.list` | `paypal` |
| `binance.list` | `binance` |
| `game-download-cn.list` | `category-game-platforms-download@cn` |
| `alibaba.list` | `alibaba` |
| `kaspersky.list` | `kaspersky` |

### Xray

从最新 Release 获取 [ohmyrules.dat](https://github.com/yurisequoia/OhMyRules/releases/latest/download/ohmyrules.dat)、[SHA-256 校验文件](https://github.com/yurisequoia/OhMyRules/releases/latest/download/ohmyrules.dat.sha256) 和 [构建来源](https://github.com/yurisequoia/OhMyRules/releases/latest/download/sources.json)。将 DAT 放在 Xray 资源目录，与通用 `geosite.dat` 共存。

| Xray 引用 | 输入文件，均相对于 `mihomo/` |
| --- | --- |
| `ext:ohmyrules.dat:cdn` | `domainset/cdn.list`、`non_ip/cdn.list`、`non_ip/microsoft_cdn.list` |
| `ext:ohmyrules.dat:download` | `domainset/download.list`、`non_ip/download.list` |

构建只读取这五份规则。精确域名、后缀、关键词和通配符分别转换成 Full、Domain、Plain 和带首尾锚点的 Regex。两个分类分别去重和排序。客户端专项规则不会进入 DAT。

## 构建与发布

使用 Python 3.11 或更新版本，只依赖标准库。在仓库根目录运行以下命令。

```sh
python -B -m unittest discover -s tests -v
python -B -m scripts.build
```

离线重建可执行 `python -B -m scripts.build --inputs PATH`。输入目录须包含 Sukka 的 `sukka.zip` 及 MetaCubeX 的 `geosite.dat` 和 `geosite.dat.sha256sum`。构建产物位于三个客户端目录及本地 `dist/`。

[GitHub Actions](.github/workflows/update.yml) 每天北京时间 07:34 定时运行，也支持手动运行或推送构建脚本、测试和工作流触发。需要默认分支允许 Actions 写入内容并创建 Release。

1. 校验上游归档路径、GeoSite 校验和及必需分类，在暂存目录生成所有输出。
2. 客户端正文有变化才更新文件头和提交。生成目录中的文件由脚本维护。
3. 仅当 DAT 的 SHA-256 变化时创建 Release，指向该次规则提交。`dist/sources.json` 记录输入摘要、规则数和上游快照信息。

首次迁移时，先确认 Release 和规则地址均可访问，再切换订阅及服务器引用。原有 `geosite-yuri.dat` 的用户需要同时更新文件名和两个 `ext:` 引用。

## 来源和许可

- 构建工具沿用 [Rules](https://github.com/yurisequoia/Rules) 和 [Geosite](https://github.com/yurisequoia/Geosite) 的处理逻辑，项目采用 [AGPL-3.0](LICENSE)。
- [SukkaW/Surge](https://github.com/SukkaW/Surge#license) 的规则经过筛选、去重、格式转换和重新编译。上游标明 `List/ip/china_ip.conf` 采用 [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/)，其 IPv4 数据来自 Misaka Network, Inc. 并经 Sukka 补充调整。相应衍生文件沿用该许可。其余 Sukka 规则按上游 AGPL-3.0 分发。
- 专项域名由 [MetaCubeX/meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) 构建，来自 [v2fly/domain-list-community](https://github.com/v2fly/domain-list-community)。保留 [MetaCubeX 许可](LICENSES/meta-rules-dat.txt) 与 [V2Ray MIT 许可](LICENSES/domain-list-community.txt)。
