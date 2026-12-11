# 港华燃气 Home Assistant 集成

![港华燃气集成图标](custom_components/towngas/brand/icon.png)

读取港华燃气网上营业厅中的：

- 账户余额
- 欠费金额
- 最近 12 期历史账单
- 上期燃气用量、费用和单价

历史账单、用气量、表数、违约金和余额抵扣会作为传感器属性提供。

## 安装

### 手动安装

1. 将本仓库中的 `custom_components/towngas` 文件夹复制到 Home Assistant 配置目录的 `custom_components` 下。
2. 重启 Home Assistant。
3. 打开 **设置 → 设备与服务 → 添加集成**。
4. 搜索并选择 **港华燃气**。

### HACS

将本仓库作为自定义集成仓库加入 HACS，安装后重启 Home Assistant。

## 配置

官网使用短信验证码和图形验证码登录，因此集成不会保存手机号、密码或验证码。你需要先在浏览器中登录，然后复制当前会话令牌。

1. 在浏览器登录苏州港华燃气 <https://suzhou.towngasvcc.com>。
2. 按 `F12` 打开开发者工具。
3. 打开 **Application / 应用 → Local Storage / 本地存储 → https://suzhou.towngasvcc.com**。
4. 找到键名为 `token` 的记录，内容类似：

   ```json
   {
     "access_token": "eyJ...",
     "refresh_token": "..."
   }
   ```

5. 将 `access_token` 和 `refresh_token` 分别粘贴到集成配置中。两项令牌均为必填。
6. 填写公司代码和户号。公司代码默认是 `SU0105`，代表苏州。户号在登录成功后可以在页面上或地址栏url上看到



## 生成的数据

| 实体 | 状态 | 主要属性 |
| --- | --- | --- |
| `sensor.*_account_balance` | 账户余额，单位 CNY | 欠费金额、费用类型、户号 |
| `sensor.*_arrears` | 欠费金额，单位 CNY | 是否有欠费、余额、费用类型 |
| `sensor.*_latest_bill` | 最近一期账单金额，单位 CNY | `history` 历史账单列表、账单月份、用气量、表数、未缴金额、违约金 |
| `sensor.*_bill_history` | 最近 6 期燃气用气概述，多行文本 | `summary` 用气概述、`bills` 历史账单列表、燃气账单数、最新账单月份 |
| `sensor.*_previous_gas_usage` | 最近一期账单用气量，单位 m³ | 账单月份、本期表数、上期表数 |
| `sensor.*_previous_gas_cost` | 最近一期账单费用，单位 CNY | 未缴金额、违约金、余额抵扣、结清状态 |
| `sensor.*_previous_gas_unit_price` | 最近一期最高阶梯单价，单位 CNY/m³ | 阶梯明细、加权平均单价、单价来源 |

“上期燃气单价”在账单跨阶梯时显示账单中最后一个实际使用的阶梯单价。完整阶梯拆分和按费用除以用气量得到的加权平均单价保存在实体属性中。

“历史账单”传感器使用综合平均单价生成最近 6 期概述，例如：

```text
202612：3.02/m³ x 38.0m³ = ￥114.76
202610：3.02/m³ x 29.0m³ = ￥87.58
```

如果希望仪表盘稳定显示为多行，可以使用 Markdown 卡片：

```yaml
type: markdown
content: |
  ### 最近 6 期用气概述
  {{ state_attr('sensor.towngas_bill_history', 'summary') }}
```

默认每 30 分钟更新一次。集成读取的是官网公开网页自身调用的接口，官网改版时接口字段可能需要相应更新。

## 令牌失效

`access_token` 是短期的 opaque token，无法从令牌内容读取固定有效期。access token 过期后，集成会使用配置中的 `refresh_token` 自动换取新令牌。

如果刷新令牌本身失效，Home Assistant 会显示“需要重新认证”。重新登录官网后，必须同时粘贴新的 `access_token` 和 `refresh_token`。

安全提示：访问令牌等同账户登录凭证。请勿提交到 Git、公开截图或日志中。诊断信息会自动隐藏令牌和户号。

## 限制

- 官网会改版；接口变化后集成可能暂时不可用。
- 官网的令牌接口没有公开稳定性承诺，因此仍可能需要定期重新认证。
- 本集成是只读的，不会缴费、充值、修改户号或提交业务。
