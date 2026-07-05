```mermaid
graph LR
    subgraph Control [1. 主控决策层]
        In([用户输入]) --> IR[1. Intent Router] --> SP[2. Slot Parser] --> TD{3. Task Dispatcher}
    end

    subgraph Pipeline [2. 状态驱动算子流水线 - 节点复用与并行运行]
        %% RAG
        TD -->|RAG问答| R1[4. Retriever] --> AW1[7. Answer Writer]
        %% 摘要
        TD -->|单篇摘要| DS2[4. Doc Selector] --> MS2[5. Map Summarizer] --> RW2[7. Report Writer]
        %% 汇总
        TD -->|Agenda汇总| R3[4. Retriever] --> MS3[5. Map Summarizer] --> GA3[6. Group Aggregator] --> RW3[7. Report Writer]
        %% 对比
        TD -->|观点对比| R4[4. Retriever] --> MS4[5. Map Summarizer] --> GA4[6. Group Aggregator] --> RW4[7. Report Writer]
    end

    subgraph Guard [3. 严格校验与确定性风控]
        AW1 --> VG1[8. Validation Guard]
        RW2 --> VG2[8. Validation Guard]
        RW3 --> VG3[8. Validation Guard]
        RW4 --> VG4[8. Validation Guard]
        
        VG1 & VG2 & VG3 & VG4 -->|OK| Out([任务结束])
        VG1 & VG2 & VG3 & VG4 -.->|Fail| FB[Fallback / 动态澄清] --> Out
    end

    subgraph State [Shared State / Job State]
        direction TB
        SD1[● intent / slots]
        SD2[● retrieved_chunks / selected_docs]
        SD3[● summaries / aggregated_result]
        SD4[● final_report / citations]
    end

    Pipeline -.-> State
    Control -.-> State
    Guard -.-> State
```
