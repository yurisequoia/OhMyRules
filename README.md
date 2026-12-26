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

Loon 和 Surge 的专项列表由根目录的 [geosite.yaml](geosite.yaml) 控制。以后只需编辑这一个文件，推送到 `master` 即触发构建。例如要提取 Steam 全部域名和其中带 `@cn` 属性的域名，可添加两行。

```yaml
steam: steam
steam-cn: steam@cn
```

文件使用单层 YAML 映射，每行一项，冒号后留空格，支持空行和 `#` 注释。左侧是文件名，省略 `.list`，使用小写英文、数字、连字符和下划线，以字母或数字开头。右侧是 [Loyalsoldier/v2ray-rules-dat](https://github.com/Loyalsoldier/v2ray-rules-dat) 的 GeoSite 分类，可选一个属性。示例中的第二行会生成 `loon/geosite/steam-cn.list` 和 `surge/geosite/steam-cn.list`。

构建保留精确域名、后缀和关键词匹配，筛选后去重。清单为空、输出名重复、分类缺失、筛选无结果或所选规则含不支持的类型（如正则）时，构建会中止。改名或删除条目后，下次成功构建会清理对应的旧生成文件，记得同步调整客户端订阅。

Mihomo 可直接加载同一份 [Loyalsoldier geosite.dat](https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geosite.dat)，用原生 `GEOSITE` 匹配分类及 `@cn` 属性。GeoIP 由内核读取 MMDB 或 DAT。仓库保留 Sukka 提供的 Mihomo 域名和 IP 规则，不为 Mihomo 生成 GeoSite 或 GeoIP 文本副本。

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

离线重建可执行 `python -B -m scripts.build --inputs PATH`。输入目录须包含 Sukka 的 `sukka.zip`，以及 [Loyalsoldier 同一次发布](https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest)中的 `geosite.dat` 和 `geosite.dat.sha256sum`。构建产物位于三个客户端目录及本地 `dist/`。

[GitHub Actions](.github/workflows/update.yml) 每天北京时间 07:34 定时运行，也支持手动运行或推送构建脚本、测试和工作流触发。需要默认分支允许 Actions 写入内容并创建 Release。

1. 校验上游归档路径、GeoSite 校验和及必需分类，在暂存目录生成所有输出。
2. 客户端正文有变化才更新文件头和提交。生成目录中的文件由脚本维护。
3. 仅当 `ohmyrules.dat` 的 SHA-256 变化时创建 Release，指向该次规则提交。`dist/sources.json` 中的 `loyalsoldier_sha256` 记录输入文件 `geosite.dat` 的摘要，`dat_sha256` 记录 Xray 输出文件的摘要。

首次迁移时，先确认 Release 和规则地址均可访问，再切换订阅及服务器引用。原有 `geosite-yuri.dat` 的用户需要同时更新文件名和两个 `ext:` 引用。

## 来源和许可

- 构建工具沿用 [Rules](https://github.com/yurisequoia/Rules) 和 [Geosite](https://github.com/yurisequoia/Geosite) 的处理逻辑，项目采用 [AGPL-3.0](LICENSE)。
- 感谢 Sukka、Misaka Network、Loyalsoldier 和 v2fly 社区提供规则与数据。第三方署名、中国 IPv4 规则的 CC BY-SA 2.0 声明及 MIT 许可全文见 [NOTICE](NOTICE)。
